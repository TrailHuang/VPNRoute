# VPN路由管理器 - 打包说明

本文档说明如何使用提供的打包脚本将VPN路由管理器编译为独立的可执行文件。

## 打包脚本概述

项目提供了三个打包脚本，满足不同需求：

1. **`build.bat`** - 简单批处理脚本（推荐新手使用）
2. **`build_advanced.bat`** - 高级批处理脚本（提供更多选项）
3. **`build.py`** - Python打包脚本（最灵活，支持命令行参数）

## 方法一：使用简单批处理脚本 (build.bat)

### 特点
- 自动安装PyInstaller
- 自动清理之前的构建文件
- 使用默认参数编译
- 编译完成后自动打开输出目录

### 使用方法
```bash
# 双击运行
build.bat

# 或在命令行中运行
./build.bat
```

### 输出
- 可执行文件：`dist\VPNRouteManager.exe`
- 编译日志：控制台输出

## 方法二：使用高级批处理脚本 (build_advanced.bat)

### 特点
- 支持命令行参数
- 提供详细的编译信息
- 支持图标文件
- 可选择是否显示控制台
- 编译完成后提供操作选项

### 使用方法
```bash
# 基本用法
build_advanced.bat

# 指定输出文件名
build_advanced.bat --name MyVPNManager

# 显示控制台窗口
build_advanced.bat --console

# 指定图标文件
build_advanced.bat --icon icon.ico

# 不清理之前的构建文件
build_advanced.bat --no-clean
```

### 参数说明
- `--name NAME`：指定输出文件名
- `--console`：显示控制台窗口（默认隐藏）
- `--no-clean`：不清理之前的构建文件
- `--icon FILE`：指定图标文件

### 交互选项
编译完成后，脚本会提供以下选项：
1. 打开输出目录
2. 运行程序
3. 退出

## 方法三：使用Python打包脚本 (build.py)

### 特点
- 最灵活的配置选项
- 支持添加数据文件
- 跨平台兼容
- 详细的错误处理
- 支持命令行参数

### 使用方法
```bash
# 基本用法
python build.py

# 指定输出文件名
python build.py --name MyVPNManager

# 显示控制台窗口
python build.py --console

# 指定图标文件
python build.py --icon icon.ico

# 添加数据文件
python build.py --add-data "data/*;data/"

# 编译完成后打开目录
python build.py --open-dir

# 编译完成后运行程序
python build.py --run-exe
```

### 参数说明
- `--name NAME`：输出文件名（默认：VPNRouteManager）
- `--console`：显示控制台窗口
- `--no-clean`：不清理之前的构建文件
- `--icon FILE`：指定图标文件路径
- `--add-data PATTERN`：添加数据文件（可多次使用）
- `--open-dir`：编译完成后打开输出目录
- `--run-exe`：编译完成后运行程序

### 高级用法
```bash
# 完整示例
python build.py \
    --name "MyVPNManager" \
    --icon "assets/icon.ico" \
    --add-data "config.json;." \
    --add-data "images/*;images/" \
    --open-dir \
    --run-exe
```

## 编译选项说明

### PyInstaller参数
所有脚本都使用以下PyInstaller参数：
- `--onefile`：生成单个可执行文件
- `--windowed`：创建GUI应用程序（无控制台窗口）
- `--name NAME`：指定输出文件名

### 输出文件
- **可执行文件**：`dist\[NAME].exe`
- **构建目录**：`build\[NAME]\`（可删除）
- **规范文件**：`[NAME].spec`（可删除）

## 故障排除

### 常见问题

1. **PyInstaller安装失败**
   ```bash
   # 手动安装
   pip install pyinstaller
   
   # 或使用国内镜像
   pip install pyinstaller -i https://pypi.tuna.tsinghua.edu.cn/simple/
   ```

2. **编译过程中出现依赖错误**
   ```bash
   # 安装项目依赖
   pip install -r requirements.txt
   ```

3. **可执行文件无法运行**
   - 检查是否有杀毒软件拦截
   - 尝试以管理员身份运行
   - 使用`--console`选项查看错误信息

4. **图标文件不显示**
   - 确保图标文件为`.ico`格式
   - 检查图标文件路径是否正确

### 调试技巧

1. **启用控制台输出**
   ```bash
   # 使用控制台模式编译
   build_advanced.bat --console
   ```

2. **查看详细日志**
   - 编译过程中的警告信息保存在`build\[NAME]\warn-[NAME].txt`
   - 交叉引用信息保存在`build\[NAME]\xref-[NAME].html`

3. **手动测试**
   ```bash
   # 先测试Python脚本是否正常运行
   python vpn_route_manager.py
   ```

## 文件大小优化

### 当前文件大小
- VPNRouteManager.exe：约8MB

### 优化建议
1. **使用UPX压缩**（需要额外安装）
   ```bash
   pip install upx
   pyinstaller --onefile --windowed --upx-dir upx vpn_route_manager.py
   ```

2. **排除不必要的模块**
   ```bash
   pyinstaller --onefile --windowed --exclude-module matplotlib vpn_route_manager.py
   ```

3. **使用虚拟环境**
   ```bash
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   python build.py
   ```

## 分发说明

### 系统要求
- Windows 7或更高版本
- .NET Framework 4.0或更高版本（通常系统自带）

### 分发文件
只需要分发`dist\VPNRouteManager.exe`文件即可。

### 配套文件
如果程序需要读取配置文件，请确保以下文件与可执行文件在同一目录：
- `disabled_routes.json`
- `requirements.txt`（仅用于参考）

## 自动化构建

### 创建自动化脚本
```batch
@echo off
REM 自动化构建脚本
echo 开始自动化构建...

REM 使用Python脚本构建
python build.py --name "VPNRouteManager" --clean --open-dir

if %errorlevel% equ 0 (
    echo 构建成功！
    
    REM 复制到发布目录
    if not exist "release" mkdir release
    copy "dist\VPNRouteManager.exe" "release\"
    copy "disabled_routes.json" "release\"
    
    echo 文件已复制到release目录
) else (
    echo 构建失败！
)

pause
```

### 使用GitHub Actions
可以创建`.github\workflows\build.yml`文件实现CI/CD自动化构建。

## 技术支持

如果遇到问题，请检查：
1. Python环境是否正常
2. 所有依赖库是否已安装
3. 杀毒软件是否拦截
4. 系统权限是否足够

---

**注意**：编译后的可执行文件只能在Windows系统上运行。如需跨平台支持，请使用相应的PyInstaller参数在不同平台上分别编译。