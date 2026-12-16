# FileOrder · 文件排序

Drag files into order, preview their new names and give each file a distinct modification time. A portable Windows utility with a Chinese interface.

**[下载 Windows x64 便携版](https://github.com/Godons2022/FileOrder/releases/latest/download/FileOrder-Windows-x64.zip)** · [版本说明](https://github.com/Godons2022/FileOrder/releases)

为电脑上用滚轮连续看图而设计。先排好图片，按空格试看，再把顺序写进文件的修改时间和文件名。FileOrder 可以同时更新文件名和修改时间，也可以只改其中一项。所有操作都在本地完成。

![网格预览](grid.png)

## 第一次使用

1. 完整解压 ZIP，保留旁边的 `_internal` 文件夹，双击 FileOrder.exe。无需安装 Python。
2. 拖入文件或文件夹。文件夹只导入第一层，跳过隐藏项、系统项和点开头的文件。重复路径自动去重。
3. 拖动调整顺序，或按文件名自然排序、按修改时间排序。点击「反转」可颠倒整个队列。双击 JPG、PNG 等图片可直接打开看图窗口。
4. 调整前后缀、起始编号、最少位数和时间间隔。右下角操作会应用到**整个队列**，选中项只用于移动和移出。
5. 核对预览并确认。文件留在各自原目录，编号跨目录连续。关闭窗口前可以撤销最近一次成功的操作。

![列表预览](list.png)

| 想要的效果 | 设置 |
| --- | --- |
| 在按修改时间倒序的设备上展示 | 第一张最新，默认时间间隔 1 秒 |
| 第一项最早，末项最新 | 第一张最早 |
| 只改文件名 | 关闭「调整修改时间」 |
| 只调整时间 | 关闭「按顺序重命名」 |

最新一项使用生成预览时的本机时间，其余向过去排列。程序不会修改 EXIF 拍摄时间或文件内容。部分看图软件按拍摄日期或导入时间显示，传输工具也可能重写时间，建议先用几份副本在目标设备上验证。

### 排好后先试看

![拖动插入线与目标序号](drag.png)

拖动时看薄荷绿插入线和浮条上的目标位置，靠近边缘可自动滚动。按 Esc 取消拖动。选中一张按空格开始，滚轮或方向键翻图，再按空格返回刚看到的位置。从队列回到常用看图软件后，第一张最新对应修改时间降序，第一张最早对应升序。重命名后也可以用文件名自然升序。

### 双图对比

![隔张一组](viewer.png)

| 模式 | 滚轮向下 |
| --- | --- |
| 单图 | 1 → 2 → 3 |
| 两张一组 | 1、2 → 3、4 → 5、6 |
| 隔张一组 | 1、3 → 5、7。点「换 B 款」切换为 2、4 → 6、8 |
| 独立翻页 | 只翻动鼠标所在的一侧 |

分组按当前队列位置计算。Ctrl + 滚轮缩放单侧，拖动查看细节。工具栏的加减键同步缩放，0 恢复适应。双击大图切换最大化，F11 全屏，Esc 退出全屏或返回队列。为控制预加载内存，查看器解码长边上限为 3200 像素，原文件保持不变。

### 快捷操作

- Ctrl + R 反转，队列内 Ctrl + Z 撤回排列（最多 30 步，增减文件或写入后清空）
- 空格试看，Esc 返回队列

- Ctrl + O 添加文件，Ctrl / Shift 多选
- Alt + ↑ / ↓ 移动选中项，Del 从队列移出（不删除磁盘文件）
- 网格下 Ctrl + 滚轮调整预览大小

### 安全边界

执行前检查文件身份、大小、修改时间和目标占用。支持同目录互换名称，遇到外部同名文件会阻止操作。跳过符号链接与多硬链接文件。写入失败时按反向顺序尝试恢复，若恢复受阻会显示错误和路径。撤销同样检查冲突。

撤销记录仅保存在内存中。强制终止、断电或其他程序同时移动文件可能留下临时文件，无法保证自动恢复。请保留重要资料备份，操作时暂停其他批量整理程序。便携版未进行代码签名。

## 开发

Windows x64，Python 3.12。在仓库目录打开 PowerShell。

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt pytest pyinstaller==6.22.3 ruff
python main.py
python -m pytest -q
ruff check .
.\build.ps1
~~~

- engine.py 生成计划、执行两阶段重命名、回滚和撤销
- preview.py 绘制队列、异步加载缩略图并处理拖放
- main.py 管理界面、规则和后台写入

源自 Pixorder。FileOrder 项目代码采用 [MIT](LICENSE) 许可。Qt、PySide6 等组件参见 [第三方声明](licenses/NOTICE.txt)。

