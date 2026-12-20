# 米家标签工坊 Web 版（Pyodide + Web Bluetooth）

基于 **Pyodide (Python WASM)** 直接在浏览器中复用原项目的 `label_renderer.py`、`block_layout.py` 与 `printer_backend.py`，通过 **Web Bluetooth API** 直连米家标签打印机 `MJBQDYJ1-WC`。

## 本地运行

在项目根目录启动任意静态 HTTP 服务：

```bash
python3 -m http.server 8000
```

然后用 **Chrome / Edge** 打开：

```
http://localhost:8000/web/
```

> 说明：Web Bluetooth 与 Local Font Access API 仅在安全上下文（`https://` 或 `http://localhost`）且支持 Web Bluetooth 的浏览器（Chrome / Edge / Android Chrome）中可用；离线编辑与导出 PNG 可在任意现代浏览器使用。
