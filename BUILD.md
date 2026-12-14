# Windows 11 x64 构建步骤

1. 在干净的源码目录中使用 Python 3.11 x64 和 pip 执行 isaac-gesture/install.bat。确认自动选中的解释器为 3.11。脚本会安装依赖、下载模型并运行测试。
2. 准备独立的 Python 3.11 x64 Windows 嵌入式发行版，解压到空目录，在 python311._pth 中启用 import site。请使用与第一步相匹配的 Python 版本。
3. 在仓库根目录中使用嵌入式解释器执行 installer-source/portable.py，生成 IsaacGesturePortable-test.zip。打包时会复制该解释器目录的顶层文件，请仅使用干净的运行时目录。
4. 使用 Windows PowerShell 运行 installer-source/build.ps1，生成 IsaacGesture_Setup.exe 和 SHA256.txt。需要系统内置的 .NET Framework 4.x C# 编译器。
5. 从较短的路径启动安装包，参数 --self-test 可使用临时模拟游戏目录执行安装、模型自检、配置保留和卸载测试，结果写入同目录 result.txt。

依赖版本记录位于 isaac-gesture/requirements-tested-lock.txt。重新构建的压缩包时间戳及依赖可能不同，发布校验值只对应 Releases 提供的文件。
