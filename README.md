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
