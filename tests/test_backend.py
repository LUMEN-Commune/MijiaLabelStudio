import asyncio
import importlib.util
import pathlib
import struct
import sys
import unittest


MODULE_PATH = pathlib.Path(__file__).parents[1] / "printer_backend.py"
SPEC = importlib.util.spec_from_file_location("printer_backend", MODULE_PATH)
pb = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = pb
SPEC.loader.exec_module(pb)


def status_frame(flags=0, battery=85, buffer_free=12345):
    body = (
        bytes.fromhex("010400")
        + struct.pack("<I", buffer_free)
        + bytes.fromhex("020400")
        + bytes((flags, 0, 0, 0))
        + bytes.fromhex("030100")
        + bytes((battery,))
    )
    return pb._frame_plain(bytes((0x10, 0x01, 0x1F)) + struct.pack("<H", len(body)) + body)


def battery_frame(command=0x0E, battery=53, *, padding=b""):
    body = (
        bytes.fromhex("0102007801")
        + bytes.fromhex("020200")
        + struct.pack("<H", battery * 10)
        + bytes.fromhex("03010000")
    )
    plain = bytes((0x21, 0x01, command)) + struct.pack("<H", len(body)) + body + padding
    return pb._frame_plain(plain)


def complete_frame():
    return pb._frame_plain(bytes.fromhex("10050C0000"))


class FakeCharacteristic:
    def __init__(self, uuid, properties):
        self.uuid = uuid
        self.service_uuid = pb.SERVICE_UUID
        self.properties = properties
        self.max_write_without_response_size = 244


class FakeService:
    uuid = pb.SERVICE_UUID


class FakeServices:
    def __init__(self, valid=True):
        self.service = FakeService() if valid else None
        self.write = FakeCharacteristic(pb.WRITE_UUID, ["write-without-response"]) if valid else None
        self.notify = FakeCharacteristic(pb.NOTIFY_UUID, ["notify"]) if valid else None

    def get_service(self, uuid):
        return self.service if uuid.lower() == pb.SERVICE_UUID else None

    def get_characteristic(self, uuid):
        if uuid.lower() == pb.WRITE_UUID:
            return self.write
        if uuid.lower() == pb.NOTIFY_UUID:
            return self.notify
        return None


class FakeBleakClient:
    mode = "success"
    last = None

    def __init__(self, target, timeout, disconnected_callback, **kwargs):
        self.target = target
        self.timeout = timeout
        self.disconnected_callback = disconnected_callback
        self.kwargs = kwargs
        self.is_connected = False
        self.services = FakeServices(valid=self.mode != "bad_gatt")
        self.mtu_size = 247
        self.notify_callback = None
        self.tx = pb._FrameStream()
        self.write_sizes = []
        self.commands = []
        self.finalize_seen = asyncio.Event()
        self.connect_started = asyncio.Event()
        self.disconnect_called = False
        FakeBleakClient.last = self

    async def connect(self):
        self.connect_started.set()
        if self.mode == "connect_block":
            await asyncio.Event().wait()
        self.is_connected = True

    async def disconnect(self):
        self.disconnect_called = True
        self.is_connected = False

    async def start_notify(self, _char, callback):
        self.notify_callback = callback

    async def stop_notify(self, _char):
        pass

    def emit(self, frame):
        self.notify_callback(None, bytearray(frame))

    async def write_gatt_char(self, _char, data, response=False):
        self.write_sizes.append(len(data))
        for plain in self.tx.feed(data):
            self.commands.append(bytes(plain[:3]))
            if plain[1:3] == bytes.fromhex("0113"):
                if self.mode == "disconnect_status":
                    self.is_connected = False
                    self.disconnected_callback(self)
                else:
                    self.emit(status_frame(flags=0x80 if self.mode == "already_printing" else 0))
            elif plain[1:3] == bytes.fromhex("050C"):
                self.finalize_seen.set()
                if self.mode == "success":
                    self.emit(complete_frame())
                elif self.mode == "fault":
                    self.emit(status_frame(flags=0x02))
            elif plain[1:3] == bytes.fromhex("050B") and self.mode == "premature":
                self.emit(complete_frame())


class ProtocolTests(unittest.TestCase):
    def test_golden_frames_from_reviewed_source_vectors(self):
        vectors = {
            bytes.fromhex("11011e010001"): "a3201000daa6330c11e09af3f87878cde69f888976e2ffb6",
            bytes.fromhex("1101130000"): "a3201000e7ccaa8df3a0390713898c7d07c0110ef8996ffe",
            bytes.fromhex("11010e0000"): "a320100079b4ca5bdd0c921fb064ade5c9f68b3842b3aefd",
            bytes.fromhex("11050c0900010200000002010000"): "a3201000cc00e96cc37223e7d3afbd5a6f181b167d4ff28b",
        }
        for payload, expected in vectors.items():
            self.assertEqual(pb._frame_command(payload).hex(), expected)

    def test_fragmented_notifications_and_junk_recovery(self):
        first = status_frame(battery=73)
        second = complete_frame()
        corrupt = bytearray(status_frame())
        corrupt[-1] ^= 0xFF
        stream = pb._FrameStream()
        self.assertEqual(stream.feed(b"junk\xa3"), [])
        self.assertEqual(stream.feed(first[1:7]), [])
        decoded = stream.feed(first[7:] + b"noise" + corrupt + second)
        self.assertEqual(len(decoded), 2)
        self.assertEqual(decoded[0][1:3], bytes.fromhex("011f"))
        self.assertEqual(decoded[1][1:3], bytes.fromhex("050c"))

    def test_captured_battery_and_status_frames_report_53_percent(self):
        backend = pb.PrinterBackend()
        backend._consume_notify(battery_frame(battery=53, padding=b"\x00" * 13))
        self.assertEqual(backend.snapshot()["battery_pct"], 53)

        backend._consume_notify(status_frame(battery=53))
        snapshot = backend.snapshot()
        self.assertEqual(snapshot["battery_pct"], 53)
        self.assertEqual(snapshot["buffer_free"], 12345)
        self.assertTrue(snapshot["status_known"])

    def test_battery_response_accepts_0f_and_rejects_malformed_layouts(self):
        backend = pb.PrinterBackend()
        backend._consume_notify(battery_frame(command=0x0F, battery=42))
        self.assertEqual(backend.snapshot()["battery_pct"], 42)

        malformed = bytearray(bytes.fromhex("21010e0e000102007801020200120203010000"))
        malformed[11:13] = bytes.fromhex("0300")
        backend._parse_payload(bytes(malformed))
        self.assertEqual(backend.snapshot()["battery_pct"], 42)

        backend._consume_notify(battery_frame(battery=99, padding=b"\x00\x01"))
        self.assertEqual(backend.snapshot()["battery_pct"], 42)

    def test_status_rejects_non_exact_battery_field(self):
        backend = pb.PrinterBackend()
        backend._consume_notify(battery_frame(battery=53))
        plain = bytearray(pb._decode_frame(status_frame(battery=5)))
        plain[20:22] = bytes.fromhex("0200")
        backend._parse_payload(bytes(plain))
        snapshot = backend.snapshot()
        self.assertEqual(snapshot["battery_pct"], 53)
        self.assertFalse(snapshot["status_known"])

    def test_raster_size_and_bounds(self):
        with self.assertRaisesRegex(ValueError, "80–1200"):
            pb.PrinterBackend._validate_print_args(bytes(12 * 79), 79, 1)
        with self.assertRaisesRegex(ValueError, "960"):
            pb.PrinterBackend._validate_print_args(bytes(959), 80, 1)
        self.assertEqual(len(pb.PrinterBackend._validate_print_args(bytes(960), 80, 1)), 960)


class FakeDevice:
    def __init__(self, name, address):
        self.name = name
        self.address = address


class FakeAdvertisement:
    def __init__(self, local_name, rssi, service_uuids=()):
        self.local_name = local_name
        self.rssi = rssi
        self.service_uuids = list(service_uuids)


class FakeScanner:
    devices = {
        "1": (FakeDevice("xiaomi.printer.label", "AA:01"), FakeAdvertisement("xiaomi.printer.label", -55)),
        "2": (FakeDevice("xiaomi_printer_label", "AA:02"), FakeAdvertisement("xiaomi_printer_label", -45)),
        "3": (FakeDevice("printer-mini", "AA:03"), FakeAdvertisement("printer-mini", -65)),
        "4": (FakeDevice("Mi Thermometer", "AA:04"), FakeAdvertisement("Mi Thermometer", -20, [pb.SERVICE_UUID])),
    }

    @classmethod
    async def discover(cls, timeout, return_adv):
        return cls.devices


async def fake_connected_printers(timeout=10.0):
    return [
        FakeDevice("xiaomi.printer.connected-duplicate", "AA:01"),
        FakeDevice("xiaomi.printer.connected", "AA:05"),
        FakeDevice("Connected Thermometer", "AA:06"),
    ]


class BackendTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.old_client = pb.BleakClient
        self.old_scanner = pb.BleakScanner
        self.old_connected_scan = pb._connected_windows_printers
        self.old_timeout = pb.PRINT_COMPLETE_TIMEOUT
        pb.BleakClient = FakeBleakClient
        pb.BleakScanner = FakeScanner
        pb._connected_windows_printers = fake_connected_printers
        pb.PRINT_COMPLETE_TIMEOUT = 0.03
        FakeBleakClient.last = None

    async def asyncTearDown(self):
        pb.BleakClient = self.old_client
        pb.BleakScanner = self.old_scanner
        pb._connected_windows_printers = self.old_connected_scan
        pb.PRINT_COMPLETE_TIMEOUT = self.old_timeout

    async def connected_backend(self, mode="success"):
        FakeBleakClient.mode = mode
        backend = pb.PrinterBackend()
        status = await backend.connect("AA:BB:CC:DD:EE:FF")
        self.assertTrue(status["connected"])
        self.assertTrue(status["status_known"])
        return backend

    async def test_success_requires_completion_and_reports_progress(self):
        backend = await self.connected_backend("success")
        if pb.sys.platform == "win32":
            self.assertIs(FakeBleakClient.last.kwargs["backend"], pb._MijiaWinRTClient)
            self.assertEqual(FakeBleakClient.last.kwargs["services"], [pb.SERVICE_UUID])
            self.assertEqual(
                FakeBleakClient.last.kwargs["winrt"], {"use_cached_services": False}
            )
        progress = []
        result = await backend.print_raster(bytes(960), 80, copies=2, on_progress=lambda a, b: progress.append((a, b)))
        self.assertEqual(result["copies"], 2)
        self.assertTrue(result["confirmed"])
        self.assertEqual(progress, [(1, 2), (2, 2)])
        await backend.disconnect()

    async def test_missing_completion_is_unknown_never_success(self):
        backend = await self.connected_backend("timeout")
        with self.assertRaisesRegex(pb.PrintOutcomeUnknown, "结果未知"):
            await backend.print_raster(bytes(960), 80)
        await backend.disconnect()

    async def test_premature_completion_does_not_confirm_job(self):
        backend = await self.connected_backend("premature")
        with self.assertRaisesRegex(pb.PrintOutcomeUnknown, "结果未知"):
            await backend.print_raster(bytes(960), 80)
        await backend.disconnect()

    async def test_fault_notification_fails_and_stops_remaining_copies(self):
        backend = await self.connected_backend("fault")
        with self.assertRaisesRegex(pb.PrinterBackendError, "缺纸"):
            await backend.print_raster(bytes(960), 80, copies=3)
        await backend.disconnect()

    async def test_exact_gatt_topology_required_before_init(self):
        FakeBleakClient.mode = "bad_gatt"
        backend = pb.PrinterBackend()
        with self.assertRaisesRegex(pb.PrinterBackendError, "FE95/001F/0020"):
            await backend.connect("AA:BB:CC:DD:EE:FF")

    async def test_scan_allows_printer_names_but_not_unrelated_fe95(self):
        backend = pb.PrinterBackend()
        found = await backend.scan(0.01)
        self.assertEqual(
            [item["address"] for item in found], ["AA:02", "AA:01", "AA:03", "AA:05"]
        )
        self.assertEqual(set(backend._devices), {"aa:01", "aa:02", "aa:03", "aa:05"})
        self.assertIs(backend._devices["aa:01"], FakeScanner.devices["1"][0])
        self.assertEqual(found[-1]["rssi"], -127)

        async def connected_failure(_timeout=10.0):
            raise RuntimeError("connected enumeration unavailable")

        pb._connected_windows_printers = connected_failure
        self.assertEqual(len(await backend.scan(0.01)), 3)

    async def test_connected_windows_enumeration_closes_temporary_devices(self):
        if pb._MijiaWinRTClient is None:
            self.skipTest("WinRT enumeration is Windows-only")

        class AwaitValue:
            def __init__(self, value):
                self.value = value

            def __await__(self):
                async def get():
                    return self.value
                return get().__await__()

        class Info:
            def __init__(self, identifier, name):
                self.id = identifier
                self.name = name

        closed = []

        class TempDevice:
            def __init__(self, address, name):
                self.bluetooth_address = address
                self.name = name

            def close(self):
                closed.append(self.bluetooth_address)

        temp_devices = {
            "one": TempDevice(0x04670003820C, "xiaomi.printer"),
            "two": TempDevice(0x000000000001, "Other"),
        }

        class BluetoothLE:
            @staticmethod
            def get_device_selector_from_connection_status(status):
                return "connected-query"

            @staticmethod
            def from_id_async(identifier):
                return temp_devices[identifier]

        class DeviceInfo:
            @staticmethod
            def find_all_async_aqs_filter(query):
                self.assertEqual(query, "connected-query")
                return [Info("one", "xiaomi.printer"), Info("two", "Other")]

        class Connection:
            CONNECTED = 1

        class ResultDevice:
            def __init__(self, address, name, details):
                self.address, self.name, self.details = address, name, details

        saved = (
            pb._WinRTFuture,
            pb._BluetoothLEDevice,
            pb._DeviceInformation,
            pb._ConnectionStatus,
            pb._BLEDevice,
        )
        pb._WinRTFuture = AwaitValue
        pb._BluetoothLEDevice = BluetoothLE
        pb._DeviceInformation = DeviceInfo
        pb._ConnectionStatus = Connection
        pb._BLEDevice = ResultDevice
        try:
            devices = await self.old_connected_scan(0.1)
        finally:
            (
                pb._WinRTFuture,
                pb._BluetoothLEDevice,
                pb._DeviceInformation,
                pb._ConnectionStatus,
                pb._BLEDevice,
            ) = saved
        self.assertEqual(devices[0].address, "04:67:00:03:82:0C")
        self.assertEqual(devices[0].name, "xiaomi.printer")
        self.assertEqual(len(devices), 1)
        self.assertCountEqual(closed, [0x04670003820C])

    async def test_writes_respect_negotiated_mtu_limit(self):
        backend = await self.connected_backend("success")
        client = FakeBleakClient.last
        client.services.write.max_write_without_response_size = 37
        client.mtu_size = 40
        client.write_sizes.clear()
        await backend.print_raster(bytes(960), 80)
        self.assertLessEqual(max(client.write_sizes), 37)
        self.assertIn(37, client.write_sizes)
        await backend.disconnect()

    async def test_disconnect_interrupts_current_print_as_unknown(self):
        backend = await self.connected_backend("timeout")
        pb.PRINT_COMPLETE_TIMEOUT = 1.0
        task = asyncio.create_task(backend.print_raster(bytes(960), 80, copies=2))
        await asyncio.wait_for(FakeBleakClient.last.finalize_seen.wait(), 1.0)
        await backend.disconnect()
        with self.assertRaisesRegex(pb.PrintOutcomeUnknown, "结果未知"):
            await task
        self.assertFalse(backend.snapshot()["connected"])

    async def test_cancelled_connect_closes_unpublished_client(self):
        FakeBleakClient.mode = "connect_block"
        backend = pb.PrinterBackend()
        task = asyncio.create_task(backend.connect("AA:BB:CC:DD:EE:FF"))
        while FakeBleakClient.last is None:
            await asyncio.sleep(0)
        client = FakeBleakClient.last
        await client.connect_started.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(client.disconnect_called)
        self.assertIsNone(backend._client)

    async def test_delayed_old_disconnect_does_not_clear_new_session(self):
        backend = await self.connected_backend("success")
        old_client = FakeBleakClient.last
        await backend.disconnect()
        await backend.connect("AA:BB:CC:DD:EE:FF")
        new_client = FakeBleakClient.last
        old_client.disconnected_callback(old_client)
        await asyncio.sleep(0)
        self.assertIs(backend._client, new_client)
        self.assertTrue(backend.snapshot()["connected"])
        await backend.disconnect()

    async def test_disconnect_wakeup_cannot_satisfy_status_refresh(self):
        FakeBleakClient.mode = "disconnect_status"
        backend = pb.PrinterBackend()
        with self.assertRaisesRegex(pb.PrinterBackendError, "连接已中断|未连接"):
            await backend.connect("AA:BB:CC:DD:EE:FF")
        self.assertFalse(backend.snapshot()["connected"])

    async def test_already_printing_rejected_before_print_command(self):
        backend = await self.connected_backend("already_printing")
        client = FakeBleakClient.last
        client.commands.clear()
        with self.assertRaisesRegex(pb.PrinterBackendError, "上一任务"):
            await backend.print_raster(bytes(960), 80)
        self.assertFalse(any(command[1] == 0x05 for command in client.commands))
        await backend.disconnect()

    async def test_winrt_backend_opens_exact_service_before_characteristics(self):
        if pb._MijiaWinRTClient is None:
            self.skipTest("WinRT backend is Windows-only")

        class AwaitValue:
            def __init__(self, value):
                self.value = value

            def __await__(self):
                async def get():
                    return self.value
                return get().__await__()

        class Result:
            def __init__(self, *, services=(), characteristics=(), status=pb._CommStatus.SUCCESS):
                self.services = list(services)
                self.characteristics = list(characteristics)
                self.status = status
                self.protocol_error = None

        class Service:
            uuid = __import__("uuid").UUID(pb.SERVICE_UUID)
            attribute_handle = 7

            def __init__(self, char_status=pb._CommStatus.SUCCESS):
                self.opened = False
                self.closed = False
                self.char_status = char_status

            async def open_async(self, mode):
                self.opened = mode == pb._SharingMode.SHARED_READ_AND_WRITE
                return pb._OpenStatus.SUCCESS

            def get_characteristics_with_cache_mode_async(self, mode):
                self.test_case.assertTrue(self.opened)
                self.test_case.assertEqual(mode, pb._CacheMode.UNCACHED)
                return Result(status=self.char_status)

            def close(self):
                self.closed = True

        class Requester:
            def __init__(self, service):
                self.service = service

            def get_gatt_services_for_uuid_with_cache_mode_async(self, service_uuid, mode):
                self.test_case.assertEqual(str(service_uuid), pb.SERVICE_UUID)
                self.test_case.assertEqual(mode, pb._CacheMode.UNCACHED)
                return Result(services=[self.service])

        old_future = pb._WinRTFuture
        pb._WinRTFuture = AwaitValue
        try:
            service = Service()
            service.test_case = self
            requester = Requester(service)
            requester.test_case = self
            client = object.__new__(pb._MijiaWinRTClient)
            client.services = None
            client._requester = requester
            collection = await client._get_services()
            self.assertTrue(service.opened)
            self.assertFalse(service.closed)
            self.assertIsNotNone(collection.get_service(pb.SERVICE_UUID))

            denied = Service(pb._CommStatus.ACCESS_DENIED)
            denied.test_case = self
            denied_requester = Requester(denied)
            denied_requester.test_case = self
            failed_client = object.__new__(pb._MijiaWinRTClient)
            failed_client.services = None
            failed_client._requester = denied_requester
            with self.assertRaisesRegex(Exception, "拒绝读取"):
                await failed_client._get_services()
            self.assertTrue(denied.closed)
        finally:
            pb._WinRTFuture = old_future


if __name__ == "__main__":
    unittest.main()
