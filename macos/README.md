# 本地 AI 控制中心 · 标准版 1.0
适用于 M5 Pro。mometal 1.7.0 和 oMLX 0.8.9 共享 Qwen4 Unbound 4bit。此仓库维护控制代码，首次离线安装还需标准版 ZIP 和模型 TAR。安装器内固定的 SHA-256 对应首版资源。无需 Git 即可运行应用。

## 另一台 Mac 开发
装好 Git 后，在 bundle 所在目录执行以下命令。bundle 是快照，不能当作可推送的远程仓库。
```sh
git clone LocalAI-Center.bundle LocalAI-Center
cd LocalAI-Center/macos
git remote rename origin offline
git switch -c mac64/ui
./manage.sh test
```
修改后先停止服务、退出菜单栏程序，再运行 ./manage.sh deploy。记录打印的回滚命令。重新打开应用验证页面、启动和聊天。脚本只部署 Python、HTML 和图标，不替换模型和环境。test 只做静态检查。

在线协作时请从审核分支提交 Pull Request，交由 hyuans 本人合并。

## 多模型与 DFlash 2

适用于已安装标准版的 Apple Silicon Mac。仅拉取仓库不会安装 Python 运行时、应用或主模型。若另一台电脑使用自行改过的多引擎版，请先比较控制台代码，避免直接覆盖。下列命令从 macos 目录执行。

### 已有五引擎控制台的 Mac

如果界面还有 MTPLX、MLX-VLM 或 Ollama，请保留该版本。标准版的本地模型选择器不会导入 Ollama 服务中的模型，也不能替代 MLX-VLM 的加速与标准模式。部署脚本会检查旧页面中的引擎标记，命中时在写入前退出。不同安装目录或自定义页面仍需人工核对。

迁移时请以五引擎版源码为基础，保留其卡片、启动命令、端口和路由。只为 MoMetal 合入草稿参数、加载确认和相应的模型偏好；其他引擎继续使用各自的 MTP、APC 或原始配置。不要将标准版目录直接拷贝到五引擎版上。

### 准备本地模型

控制中心启动时读取当前用户的 `~/Library/Application Support/LocalAIStandard/work/engines/weights/`。已在该目录中的模型无需重新复制。可在该目录放入指向可信模型的软链接，名称即 API 模型 ID。新增、删除或改名后，退出并重新打开菜单栏应用以更新清单。

- 每个 MLX 模型使用一个包含 config.json 和 safetensors 权重的子目录。MoMetal 和已安装的 oMLX 使用各自的模型设置。
- GGUF 文件仅在 MoMetal 中列出。标准分片文件仅显示第一片。列表按本地文件格式发现模型，实际加载还取决于引擎版本、架构与可用内存。
- 每个引擎分别记住最近选择的模型。上下文和 DFlash 开关按引擎、模型 ID 保存到控制中心的 context.json。只有加载成功才保存。切换失败时尝试恢复原模型。未启用自动切换或开机加载。
- 仅 MoMetal 下匹配 Qwen4 35B A3B 架构参数的模型可启用此草稿。已验证的去限制版为 [abuarchive 的 MLX 4bit](https://huggingface.co/abuarchive/Qwen4-35B-A3B-abliterated-MLX-4bit)，目录名保留为 `Qwen4-35B-A3B-abliterated-MLX-4bit` 才会启用专用参数与 CodeBuddy 兼容端口 18089。通用 API 为 `http://127.0.0.1:8097/v1`。切换模型时，客户端的模型 ID 也需匹配。
- Qwen4 默认可选 256K 输入并额外预留 4096 tokens。其他模型请按实际能力调整。引擎会验证草稿是否成功加载，无法仅凭配置保证所有衍生模型兼容。

### 在另一台 Mac 部署

确认没有正在处理的请求，在控制中心停止引擎，从菜单栏退出。以下脚本将 [RadixArk DFlash 2](https://huggingface.co/RadixArk/Qwen4-35B-A3B-Dflash2) 安装到 weights 旁的独立目录。下载约 790 MB，固定版本并检查两个文件的 SHA-256。也可把已下载的草稿目录作为脚本的第一个参数离线导入。已有目录只校验，绝不覆盖。

```sh
./packaging/install-dflash.sh
./manage.sh test
"$HOME/Library/Application Support/LocalAIStandard/runtime/bin/python3" -Es tests/test_models.py
./manage.sh deploy
```

保留部署输出的回滚命令。重新打开应用，在「本地模型」选择权重，勾选 DFlash 2，点击「启动服务」或「应用配置并重载」。通过 `curl -s http://127.0.0.1:8097/health` 核对 model、dflash 和 input_limit。停用时取消勾选并应用。

### 可选的 MoMetal 适配

标准版 Unbound 继续使用原有 MoMetal。使用上述混合精度去限制版权重且原二进制无法兼容时，停止服务后执行以下命令。需要 Apple Silicon、Git、CMake 3.24+ 和 Apple Command Line Tools。

```sh
./packaging/mometal/build.sh
```

脚本从 [MoMetal 固定提交](https://github.com/tinjakr/mometal/tree/0cc6b915dcf60d4f773a6fd572b198bf07203db5) 独立构建，缺少离线 Metal 工具时使用运行时着色器编译。补丁在内存中转换共享专家门控及部分混合精度权重，不改写原模型。合成测试通过后安装到 work/engines/mometal-abliterated，保留原版。首次加载可能较慢。补丁随附上游 MIT 许可证。控制台回滚仅恢复控制代码，草稿和独立运行时保留在各自目录。
