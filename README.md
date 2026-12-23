# 小狗白板（puppy-board）v1.2.0

手绘、形状、文本、便签、连线、撤销重做、模板、SVG/JSON 导出；v1.1 新增无限画布缩放/平移、图片插入、便签分组/投票/负责人、PNG 与 Markdown 导出、文本查找定位；v1.2 新增框选多选/元素拖拽/对齐分布/复制/锁定/图层顺序/适应全板。

## 功能
- 手绘笔、矩形/椭圆/菱形、文本、便签、连线（箭头）、撤销/重做、配色
- 无限画布基础：滚轮以光标为锚缩放（10%–500%）、平移工具/中键拖动、放大/缩小/重置按钮、网格点背景；元素坐标不随视图漂移，视图随 JSON 保存，v1 旧 JSON 可直接打开
- 图片插入：本地文件引用+尺寸存入 JSON；SVG 默认引用路径，GUI 导出/GUI `--embed-images` 可 base64 内嵌（注释标注内嵌字节数）；文件缺失时红框占位并明确提示。GUI 内 PNG/GIF 真显示，JPG 等占位显示（SVG 引用正常）
- 便签增强：颜色组（想法/待办/进行中/风险/完成/疑问）、负责人 @标记、投票点👍计数（投票工具点便签 +1，CLI `vote`），模板自带分组/负责人
- 模板：头脑风暴/看板/流程图/SWOT/复盘
- 导出：SVG（矢量、含文字）、PNG（纯标准库光栅化）、Markdown 大纲（便签按组+投票排序）、JSON（可再编辑）
- 选择与排版（v1.2）：选择工具点选/Shift 加选/拖空白框选、拖元素批量移动（一步撤销）；复制（Ctrl+D）、删除（Del）、全选（Ctrl+A）、方向键微移；锁定（锁定后不可移动/删除/框选，🔒标记）；左/顶/水平居中/垂直居中对齐、水平/垂直分布；图层置顶/上移/下移；适应全板一键装下所有元素
- 查找定位：按文本/负责人/分组搜元素，GUI 高亮红框并把视图居中到结果；CLI `search` 输出元素中心坐标

## 运行
```bash
python puppy_board.py                              # 图形界面
python puppy_board.py templates
python puppy_board.py template kanban -o board.svg --json board.json
python puppy_board.py export board.json -o board.png        # 或 .md / .svg（--embed-images 内嵌图片）
python puppy_board.py search board.json 发布
python puppy_board.py add-image board.json photo.png --x 100 --y 100
python puppy_board.py vote board.json 3 --delta 1
python puppy_board.py info board.json
python puppy_board.py arrange board.json align-left 3 6 9   # 或 duplicate/delete/lock/front/distribute-h 等
python puppy_board.py fit board.json --width 1100 --height 560
python -m unittest discover -s tests -v
```

纯标准库 + tkinter，无广告、无会员、无捆绑弹窗。打包：`pip install pyinstaller && python build.py`。

## 诚实说明
- 单机白板：无多人实时协作、无云同步、无小地图（v1.2 已有框选多选与元素拖拽移动）；无元素缩放/旋转手柄、无组合/解组、无箭头绑定形状（移动形状箭头不跟随）。
- PNG 无字体库：文本画为占位横条（位置/长度示意）、图片画占位框、投票画红点；要看真实文字/图片请用 SVG 或 Markdown。
- 图片 JSON 只存本地路径：换电脑/移动文件后会显示缺失（会明确提示）；要随文件走请导出内嵌图片的 SVG。
