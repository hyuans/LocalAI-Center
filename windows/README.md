# Windows 控制中心 · 开发版

面向已有 Strata 安装的 Windows 主机。源码不含引擎、驱动、权重或安装器。

1. 将 control-panel 放在 Strata 目录旁，将仓库根目录的 shared 复制到 control-panel/shared。升级前备份旧面板及配置，已有自定义 engines.py 时先迁移配置。
2. 使用 Strata/.venv/Scripts/python.exe 安装 psutil。面板从相邻的 Strata/strata-*.json 发现配置，需要 args、tokenizer、model_name 和 --max-context。仅加载自己信任的本机脚本和配置。
3. 用该解释器运行 control-panel/launch.py，或运行 panel.py 后打开 http://127.0.0.1:8765 。监控在 /monitor，模型对比在 /compare。
4. 如需与 Mac 客户端使用相同端口，可另行运行 compat.py。8097/v1 代理当前模型的 models 和 chat/completions，8098 跳转到监控。所有服务限本机访问。旧客户端仍可直连 8080、8091、8003。

## 可选引擎

在 control-panel/profiles.json 中按需定义 basalt-sc117 或 seppia-heretic。键值为对象，填写 engine、name、subtitle、quant、variant、model_name、port、exe、script、files 和 logs。路径相对于面板目录的上两级，也可使用绝对路径。files 和 logs 是路径数组。

- Basalt-Ada 使用 8091，files 首项为启动配置 JSON，需含 models[0].max-context。logs 末项是服务日志。
- Seppia 使用 8003，files 首项为主权重。启动脚本中的上下文参数采用单引号数组形式 '--ctx','262144'，logs 末项是错误输出日志。
- 脚本须支持 -NoBrowser。面板用可执行文件路径、serve 参数及 files 首项识别进程。请先独立验证引擎能启动。

## 测试与限制

从仓库根目录运行 python windows/test_compare.py。轮测会依次卸载与加载模型，只在空闲时手动确认。取消在当前步骤结束后处理，随后尝试恢复原服务。主面板停止按钮会直接要求停服。测试报告保存在本机 scores-v1.json。

目前仅在已有运行环境中验证了面板和单模型评测。跨引擎切换、安装及卸载仍需在目标设备验收。

## Seppia 推理优化实验室

先按根目录说明安装 quickjs-ng 并启动 Seppia Qwen4 Heretic v3，打开控制台 /lab。页面支持七个预设和一项自定义配置，每项可运行一至三轮。设置只随评测请求发送，其他客户端沿用原配置。每轮按相反顺序交替运行，长输入使用不同批次标识以减少前缀缓存复用。运行期间请避免其他推理负载。

单组执行 CodeBuddy 专项 15 题。取各轮平均质量和平均请求总耗时，速度分按最快用时与该方案耗时之比计算。只对完成全部轮次的方案排名。结果保存在控制面板目录的 tuning-v1.json，包含测试提示词与答案，请勿提交。可用 python windows/test_lab.py 测试参数校验和调度。
