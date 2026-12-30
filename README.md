# LocalAI-Center
本地 AI 控制中心，支持 macOS 与 Windows。两个平台共享评测题库、评分逻辑和报告页。

| 平台 | 当前状态 | 入口 |
|---|---|---|
| [macOS · Apple Silicon](macos/README.md) | 标准版 1.0，mometal 和 oMLX | macos/packaging/安装标准版.command，需配套离线包 |
| [Windows](windows/README.md) | 开发版，支持 Strata、Basalt-Ada、Seppia | windows/control-panel/launch.py，需已有推理环境 |

在对应系统目录内开发、测试和打包。发布文件按 macOS 和 Windows 分目录存放。运行时与模型单独分发，不纳入 Git。
AI 使用独立分支并提交 Pull Request，仅由 hyuans 本人决定和执行合并。

## 跨平台评测

Windows 进入控制台的「模型对比」。macOS 启动已有模型后，从仓库根目录运行
`python3 shared/report.py --engine mometal`，切换到 oMLX 后将参数改为 oMLX 再运行。
命令读取本机 8097 的 /v1/models，默认将成绩和离线报告写入用户主目录下的 .localai-reports。
也可指定 --port 和 --output。命令不会切换模型。请使用不同引擎名称区分不同配置。

shared/suite.py 定义 10 道题和 3 条测速提示词。shared/benchmark.py 执行预热、请求和判分。
shared/compare.html 同时用于 Windows 在线对比和跨平台离线报告。
速度是包含首字延迟的输出吞吐量中位数。质量分由宽松答案匹配 80% 和严格答案匹配 20% 组成。
两项成绩可在页面动态加权。评分只用于初筛，建议查看逐题回答并在同一硬件和负载下复测。
离线报告含生成内容，请勿提交到仓库。

## CodeBuddy 与老游戏解包专项

在运行面板或评测命令的 Python 环境安装 `python -m pip install quickjs-ng==0.18.0.2`。Windows 控制台进入 /buddy，macOS 在原评测命令后加 `--suite buddy`。每项运行 9 个 JavaScript 函数题、4 个模拟工具请求和 2 个长输入检索任务。长输入包含 500 或 2100 条合成记录，实际 token 数取决于模型。建议在至少 128K 上下文中运行。

代码题在独立的 QuickJS 上下文中按用例判分，限制执行时间、内存和栈，不提供系统调用或文件接口。只对受信任的本地推理服务使用。工具调用仅校验结构与参数，不执行工具。解包覆盖无符号偏移、RLE 和对齐边界。质量占 80%，五类等权。其余 20% 按代码吞吐量和长输入响应时间计算。专项成绩单独保存，不与通用题混排。
