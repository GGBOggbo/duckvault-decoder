# 解码稳定性与可点击拖拽区设计

日期：2026-06-20

## 目标

修复 Windows 打包版在每次解码完成后整个图形界面异常退出的问题，并让顶部拖拽区域可以通过点击主动选择图片或文件夹。

## 根因

当前后台工作线程完成任务时，通过 Python `lambda` 直接调用 `refresh_table()`。
实测 Qt 输出跨线程 GUI 警告，包括：

- `QObject::setParent: Cannot set parent, new parent is in a different thread`
- `QBasicTimer::start: Timers cannot be started from another thread`

Qt 控件只能由主线程操作。macOS 测试环境可能继续运行，但 Windows 打包版可能因此崩溃退出。

## 修复设计

### 主线程安全更新

- `MainWindow` 增加显式 Qt Slot，用于接收任务更新和进度更新。
- 后台 `DecodeWorker` 只发出数据和完成信号，不直接或间接操作控件。
- 移除跨线程信号连接中的 GUI 更新 `lambda`。
- 工作线程结束时仍只清理线程对象，不关闭窗口或应用。

### 可点击拖拽区

- `DropLabel` 增加点击信号。
- 单击拖拽区域后显示一个小菜单：
  - 选择图片
  - 选择文件夹
- 原有“选择图片”“选择文件夹”按钮保留。
- 拖放行为保持不变。

## 测试

- 自动运行一次真实后台解码任务。
- 等待任务结束后，断言主窗口仍然可见。
- 捕获 Qt 消息，断言没有跨线程 GUI 警告。
- 点击拖拽区域，断言选择菜单出现且包含两个入口。
- 保持现有解码、批量、密码和界面测试全部通过。

## 交付

- 更新源码和测试。
- 生成新的 Python 3.10/3.11 Windows 构建包。
- 用户在 Windows 上重新运行构建脚本，得到修复后的 EXE。
