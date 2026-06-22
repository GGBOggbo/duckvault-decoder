# DuckVault Decoder（鸭鸭图批量解码器）

一个离线 Windows 图形工具，用来恢复 `copyangle/SS_tools` 鸭鸭 PNG 中隐藏的
图片、视频或文本。

## Windows 使用方法

1. 双击 `鸭鸭图批量解码器.exe`。
2. 拖入一张、多张 PNG 或整个文件夹；也可以直接点击顶部拖拽区域选择图片或文件夹。
3. 如果这些文件使用相同密码，在密码框输入统一密码。
4. 点击“开始解码”。
5. 结果保存在每张源图旁的 `解码结果` 文件夹。
6. 密码不同的失败项可以点击“输入密码重试”。

源 PNG 必须保持无损。截图、缩放、聊天软件压缩或图片编辑软件重新保存，
都可能破坏隐藏数据。

## 功能

- 支持多文件和递归文件夹导入。
- 支持 2、6、8 位三种 SS_tools 载荷格式。
- 恢复 PNG 图片、MP4 视频、TXT 文本和未知二进制。
- 支持统一密码和单项改密码重试。
- 同名结果自动增加序号，不覆盖已有文件。
- 单个文件失败不会中断整个批次。

## 隐私与安全

- 程序完全离线，不上传文件。
- 不保存密码，不修改源 PNG。
- 结果只写入源图旁的 `解码结果` 文件夹。
- 上游格式使用自定义 SHA-256 密钥流 XOR；它用于格式兼容，不应视为现代强加密。

## 从源码运行

需要 64 位 Python 3.10 或 3.11：

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m duck_decoder.main
```

## 构建单文件 Windows EXE

在 Windows 10/11 x64、Python 3.10 或 3.11 环境运行：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-windows.ps1
powershell -ExecutionPolicy Bypass -File scripts\smoke-test-windows.ps1
```

EXE 和 SHA-256 校验文件生成在 `dist` 目录。
