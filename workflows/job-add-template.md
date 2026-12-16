# /job-add-template —— 换一套简历 / 求职信模板

注册简历或求职信模板。确认引擎、字体、排版和页数上限，试编译通过后再激活。`/job-cv` 使用定制简历模板，日常投递仍用主简历。

用户跟命令一起给的输入，可能带一个子命令、一个文件路径，也可能什么都没有。

下面这几步**按顺序**走。

---

## Step 0：解析参数

- 输入里带 `--list` → 跑下面的 **列出模式**，然后停。
- 输入里带 `--use <名字>` → 跑下面的 **切换模式**，再带着解析出来的模板信息进 **Step 5：激活**。 `--use default` 还原到框架默认模板——**按类型**删除对应的激活文件（还原哪一类、怎么问，见 Step 5 的还原规则）。
- 输入里带文件路径、或者 @ 了某个文件 → 把它当作模板来源，带进 Step 1。
- **没给任何参数** → 先跑 **列出模式**（列出已装模板与当前激活的那套），
  然后问一句「换一套，还是加一套新的？」，按答案进切换模式或 Step 1。
  一套都还没装时不必多问，直接说明并进登记流程。


### 列出已装的（列出模式）

```bash
python tools/template_registry.py
```

按类型展示模板及编译要求，对照当前用户激活文件标出正在用的模板，然后结束。

### 换一套（**切换模式**）

`--use default` 直接按 Step 5 还原。其它名字按安装清单精确匹配，无匹配时提示 `/job-add-template --list`，跨类型重名先让用户指定类型。

```bash
python tools/template_registry.py --type <cv或cover_letters> --name <名字>
```

核验成功则按返回的骨架、排版信息和激活路径进入 Step 5。

---

## Step 1：模板的类型与来源

问用户（输入里已经答过的就跳过）：

1. **类型：** 这是**简历**模板还是**求职信**模板？
2. **来源：** 模板在哪？下面几种都收：
   - 一个 `.typ` 文件（Typst）或 `.tex` 文件（LaTeX，可以再带 `.cls`/`.sty`）的路径，或者 @ 一下
   - 直接粘过来的 Typst 或 LaTeX 源码
   - 一个目录，里面装着模板和它的附件（类文件、字体、图片）

**给过来的文件全都要读。** 模板引用了标准 TeX 发行版里没有的文档类或宏包（比如自定义的 `.cls`）时，跟用户确认那个文件他有没有；没有就问他要——**缺了它这套模板根本编译不出来**。

---

## Step 2：把用法问清楚记下来

把正确使用这套模板所需要的信息问清楚。**先尽量从源码里自己推**（documentclass、`\fontspec` 调用、页面尺寸、配色），然后把推出来的结果摆给他确认——**不要抓瞎地一条条问**。

要收齐这些：

1. **名字** —— 一个短的连字符标识（如 `awesome-cv`、`classic-serif`）。

   **定下名字后，先跑一次撞名检查**——模板库全 clone 共享，重名即覆盖别人的骨架：

   ```bash
   python tools/template_usage.py --name <name>     # 有人正在用则退出码 1
   ```

   退出码 1 就换个名字。已存在的目录也不覆盖，可用 `<name>-v2` 注册新版。
2. **排版引擎**：默认 `typst`。若你的模板是 LaTeX，可选 `xelatex` 或 `lualatex`
   —— 框架支持，但你需要自行安装 TeX 发行版与中文宏包（ctex/xeCJK）。
   选择 LaTeX 时，务必在模板说明中记录所需宏包与字体。
3. **字体** —— 这套模板用了哪些字体、它们从哪来：
   - **随模板附带的字体文件**（`.ttf`/`.otf`）：Step 3 里把它们拷进模板目录，并把 `\fontspec` 调用里用的相对 `Path` 记下来。
   - **系统字体 / TeX 发行版自带的字体**：记下字体名，并注明**用户机器上必须装了它**。
4. **样式规矩** —— 填这套模板时**必须保住**的那些：配色、章节顺序、标题样式、间距惯例、要点的写法、日期格式。
5. **页数上限** —— 编译出来的 PDF **硬性**页数。默认：简历 **2 页**，求职信 **1 页**。`/job-apply` 的「编译 + 检查」循环会照着它卡。
6. **已知的坑**（可选）—— 碰到某类内容就会炸的宏（比如自带模板里 `\lettercontent{}` 与 `itemize` 打架那个）、需要转义的字符、**不许调换顺序**的章节。

---

## Step 3：把模板存进去

模板库本身（`templates/cv/`、`templates/cover_letters/`）在仓库根、全用户共享，不按
活动用户解析；按活动用户解析的只有激活文件 `templates/active-*.md`。

确认模板名未占用。先将 `engine`、`fonts`、`rules`、`pages`、`packages`、`pitfalls` 作为 JSON 从标准输入传给脚本。保留返回的清单草稿，任何错误都先解决。

```bash
python tools/template_registry.py --type <cv或cover_letters> --name <名字> --manifest
```

建模板目录：

- CV：`templates/cv/<名字>/`
- 求职信：`templates/cover_letters/<名字>/`

往里写：

1. **`template.typ`（typst）或 `template.tex`（LaTeX）** —— 模板骨架。把源文件里所有个人数据
   换成占位符，**占位符名从 `profile.example/candidate.md` 里现取**（`[YOUR_NAME]`、
   `[YOUR_PHONE]`、`[YOUR_EMAIL]`、`[YOUR_CITY]`、`[YOUR_PORTFOLIO_URL]` ……），
   这样模板才可分享、且不绑定某个人。结构、前导、样式原样保留。


2. **类文件 / 样式文件** —— 把 `.cls`/`.sty` 一并拷到 `template.tex` 旁边。
3. **`fonts/`** —— 附带的字体文件拷到这里，**目录层级要照 `\fontspec` 的 `Path` 所期望的那样摆**。再把 `template.tex` 里的 `Path` 改成**相对模板目录**的路径。
4. 写入之前生成的 `TEMPLATE.md`，试编译后补充发现的问题。

## Step 4：**必须**验证它真的编译得过

**没有成功编译过一次，就不许登记。** LaTeX 模板「看着没问题」却编译不出来是常态：字体缺了、类文件缺了、引擎对不上，都会。

1. 把骨架拷成同目录下的一个临时文件（typst 是 `_compile_test.typ`，LaTeX 是 `_compile_test.tex`），把每一个 `[占位符]` 都填上**像真的一样**的假数据（姓名、一行联系方式、一条教育经历、一段带 3 个要点的工作经历——**内容要够把版面撑起来**）。
2. 按所选引擎分支编译。**两个分支都编译第 1 步那份填好假数据的临时文件，
   产物都落在模板目录里**——第 5 步要删的就是它们：
   - `typst` →
     ```bash
     cd templates/<type>/<name> && typst compile _compile_test.typ _compile_test.pdf
     ```
   - `xelatex` / `lualatex` →
     ```bash
     cd templates/<type>/<name> && <engine> -interaction=nonstopmode _compile_test.tex
     ```

   回到仓库根执行校验，将实际生成的 PDF 路径传入。

   ```bash
   python tools/template_registry.py --type <类型> --name <名字> --pdf <文件>
   ```
3. 编译失败：把相关的报错行给用户看，判断病因（字体文件缺失、引擎选错、类文件缺失），能自己修的就修（比如字体的 `Path` 值），然后重编。**修这件事需要只有用户才有的东西时**（缺的字体文件、有授权限制的类文件），**问他要，然后等**。
4. 编译成功后**把 PDF 读一遍**，确认版面确实是正常的（文字没有重叠、字体加载上了、以这点假数据来说页数合理）。**过程中撞见的意外全部记进清单的「已知的坑」。**
5. 删掉试编译留下的临时文件与产物：`_compile_test.typ` / `_compile_test.tex`、`_compile_test.pdf`，以及 LaTeX 引擎产生的 `_compile_test.aux`、`_compile_test.log`、`_compile_test.out`、`_compile_test.fls`、`_compile_test.fdb_latexmk`、`_compile_test.synctex.gz` 等所有 `_compile_test.*` 副产物（typst 只产生 `.pdf`，没有这些中间文件）。

**测试编译不过，就不许进 Step 5。**

---

## Step 5：激活这套模板

激活时写的是**活动用户的**激活文件（活动用户路径解析见 `AGENTS.md`「活动用户与多用户」）：

- CV 模板 → `templates/active-cv.md`
- Cover letter 模板 → `templates/active-cover-letter.md`

写入前先确认仓库根的 `.active_user` 存在且非空。缺失或为空 → **停下**并引导用户跑
`/job-user`，**不要**退回仓库根写 `templates/active-cv.md`：根级激活文件被 gitignore 兜底，
`git status` 不会提醒，生成材料时也读不到它。

生成相应材料前先读激活文件。共享指引 `05-cv-templates.md`、`06-outreach-templates.md` 只读，不写入个人设置。

从切换模式走到这一步的，用刚才从 `TEMPLATE.md` 解析出来的那份模板信息；从新登记流程走到这一步的，用 Step 2-4 里收集并验证过的那份。

激活文件的内容**照抄下面这份，不要改**：

```markdown
# 激活模板（由 /job-add-template 管理，勿手改）

> **已切换到自定义模板：`<名字>`**
>
> 现在启用的是一套自定义模板。**本块与 `05-cv-templates.md` / `06-outreach-templates.md` 里自带的说明冲突时，以本块为准。** 那两份里讲结构的部分（按岗裁剪、页面预算、怎么删内容）**仍然适用**。
>
> - **骨架文件：** `templates/<类型>/<名字>/template.typ`（typst）或 `template.tex`（LaTeX）—— 结构参照它，不要再参照自带模板
> - **清单：** `templates/<类型>/<名字>/TEMPLATE.md` —— **动笔之前先读它**，样式规矩与已知的坑都在里面
> - **用这个引擎编译：** `<引擎>`（**不是**自带说明里点名的那个）
> - **字体：** <字体说明；附带字体的话，连它的 Path 一起写上>
> - **页数上限：** **不超过** <N> 页（**判的是上限，不是「恰好」**——内容压不满就少写，
>   见 `05-cv-templates.md`「页数」一节）
> - **产物写到哪：** 写入**活动用户的** `documents/applications/<公司>_<岗位>/`（CV 为 `resume.pdf`；cover letter 产出格式见 `06-outreach-templates.md`）；模板要用的 class / 字体文件一并拷进输出目录，或用相对路径引用
```


规矩：

- 每类型至多一个激活文件；切换 = 整文件覆写，不叠加。
- **`--use default` 按类型还原**：删掉哪个激活文件就还原哪一类，**绝不默认两个都删**
  （另一类的注册是用户单独做过的，删掉即静默失效）。
  - 用户说了类型（`--use default cv`、「简历换回默认」等）→ 只删对应那一个。
  - 没说类型 → 先看两个激活文件实际存在几个：只有一个 → 删它，并在 Step 6 说明还原
    的是哪一类；两个都在 → 用结构化提问确认（仅简历 / 仅求职信 / 两类都还原），不要
    替用户决定；一个都没有 → 什么都不删，直接告诉用户当前已经是默认模板。
  - 还原后按 `job-apply.md` 的 5.0 决议表执行。定制简历沿用 `resume/main.typ` 的前导，求职信使用 `cover_letter/template.typ`。
- 不触碰激活文件之外的任何文件。

---

## Step 6：确认

告知模板类型、名称、编译结果、页数上限与激活范围，说明下次生成材料会用哪套模板及如何通过 `/job-add-template --use default` 还原。
