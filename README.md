# 以撒手势控制器 · Isaac Gesture

用摄像头控制《以撒的结合：忏悔+》。左手移动，右手射击，双手比心使用主动道具。

## 下载安装

前往 [最新版本](https://github.com/yunye597-cloud/Isaac-Gesture/releases/latest)，在 **Assets** 中下载 **IsaacGesture_Setup.exe**（约 262 MiB）。只需要这一个文件，页面自动生成的 Source code 压缩包不用于安装。

适用环境为 Windows 11 x64、Steam 版 Repentance+ 和可用的摄像头。安装包自带 Python、OpenCV、MediaPipe、手部模型及配套 Lua Mod，无需订阅创意工坊。游戏内 Lua 无法独立运行这套摄像头识别程序，因此采用独立安装包分发。

1. 退出游戏和旧版控制器，运行安装包，确认自动检测到的游戏目录。也可手动选择含 `isaac-ng.exe` 的文件夹。
2. 想从 Steam 正常启动时自动识别，请保留登录联动选项。若不启用，请通过安装器创建的桌面快捷方式启动。
3. 安装完成后打开游戏，在 Mods 菜单确认 **Isaac Gesture Bridge** 已启用。避免同时加载同名副本。

## 常用操作

| 手势 | 功能 |
| --- | --- |
| 左手伸出食指 | 八方向移动 |
| 右手伸出食指 | 四方向射击或蓄力 |
| 右手食指保持指向，展开拇指 | 释放蓄力 |
| 握拳 | 停止对应操作 |
| 左手 V / 右手 V | 放炸弹 / 使用卡牌或胶囊 |
| 右手竖小拇指 | 按住 Ctrl |
| 双手比心 | 使用主动道具，念力改用左手摊掌 |

**Ctrl + Alt + P** 暂停或恢复。**Ctrl + Alt + H** 显示或隐藏预览，隐藏时摄像头仍在工作。

## 隐私与测试范围

程序在本机处理摄像头画面，读取游戏日志判断联动状态，仅在游戏前台模拟按键。诊断记录保存在安装目录的 logs 文件夹中。选择登录联动后，助手会在 Windows 登录时等待游戏，退出游戏后停止摄像头，助手继续等待。

安装包尚未签名，请核对发布来源和 SHA-256。已测试模拟目录安装、模型推理和卸载，尚未在另一台干净的 Windows 11 设备完成实机验收。

## 卸载

关闭游戏和控制器，在 Windows 设置 → 应用 → 安装的应用中卸载「以撒手势控制器」。安装器会保留安装前已有的同版 Mod、已修改的 Mod 文件和个人配置。若此前启用过旧版联动，卸载会恢复备份的旧快捷方式，请按需在旧版中取消联动。

保留的配置位于 `%LOCALAPPDATA%\IsaacGestureLocal.config.json`。升级前先卸载旧版，再运行新安装包。

## 从源码运行

进入 `isaac-gesture`，使用已有的 64 位 Python 3.10–3.12（含 pip）运行 `install.bat`。它会下载依赖和 Google MediaPipe Hand Landmarker 模型并验证模型 SHA-256。运行 `test.bat` 执行测试，`start_debug.bat` 可安全预览。

将 `isaac_gesture_bridge` 目录复制到游戏的 `mods` 下，启用对应 Mod 后用 `start_game.bat` 启动。已安装发行版时请避免启动多个副本。

安装器源码位于 `installer-source`。构建需要另备 Windows x64 嵌入式 Python 3.11 和匹配的依赖，仓库不包含第三方运行时二进制文件。详情见 [构建说明](BUILD.md)。
