# ChatGPT Linux：显示“控制其他设备”

[English](README.md) · 简体中文 · [فارسی](README.fa.md) · [Русский](README.ru.md) · [Español](README.es.md)

为兼容的 ChatGPT Linux 桌面客户端恢复 **设置 → 连接 → 控制其他设备** 入口的可回滚补丁。克隆即可运行，无需安装辅助软件包或额外 Python 依赖。

> **更新 — 2026-12-14：** 在我们的 **Manjaro Linux（滚动发行版，x86_64）** 系统上，**ChatGPT 26.1212.21740** 无需此界面补丁即可显示 **控制其他设备**。两个应用归档的 SHA-256 校验值均与已安装的软件包一致。**如果该标签已经可见，请勿应用补丁。** 此观察仅涵盖该版本和环境；授权及 TPM 访问仍需单独考虑。

> **状态：有限维护。** 暂无新功能开发计划。仓库保留供仍受影响的旧版本及恢复操作使用；维护仅限于关键问题修复和文档更新。

![界面示意图：修补前后“控制其他设备”入口的变化](docs/assets/before-after.png)

## 工作原理

启动器查找客户端并检查应用身份、JavaScript 结构、文件权限及 SHA-256 完整性。它只修改 `app.asar` 中已知的界面显示判断，保持归档大小与偏移不变；保存并验证原始备份后，以原子替换方式应用补丁。不兼容的安装保持原样。

登录、MFA、设备配对和服务端权限不受修改。

## 已测试的兼容性

已在 **Manjaro Linux（滚动发行版，x86_64）** 和 ChatGPT **26.1120.50957**（软件包 `26.1120.50957-1`）上验证自动发现、修补、恢复、授权及远程连接。原项目曾在 Debian/Ubuntu 系统上测试 **26.1027.30824**，但未记录具体系统版本。详见[验证范围](docs/implementation.md#validation-scope)。其他安装会进行结构检查，不默认兼容。

全部 48 项测试也已在 Debian 13、Fedora 44 和 Arch Linux 容器中通过。容器测试验证工具及合成归档，不验证桌面客户端、真实 TPM 硬件或重启后的权限持久性。

**2026-11-30 的观察记录**：所测试的未修改 Linux 版本（`26.1120.50957`）隐藏了该标签。现有客户端代码及修补后成功的连接，并不代表 Linux 获得官方支持，也不能解释功能的发布决策。

## 运行

要求：Linux、Python **3.10+**、兼容且可写的客户端安装，以及修改文件所需的管理员权限。以普通用户运行，启动器会在必要时调用 `sudo`。

```sh
git clone https://github.com/themaqs/chatgpt-linux-show-devices.git
cd chatgpt-linux-show-devices
python3 run.py --check
python3 run.py
```

应用或撤销补丁前请完全退出 ChatGPT。完成后重新打开，并按正常流程授权。

自定义位置或存在多个安装时，请指定归档：

```sh
python3 run.py --source /absolute/path/to/resources/app.asar
```

每次更新 ChatGPT 后，先检查标签是否已原生开放；若已开放，请停止使用此临时补丁。否则，完全退出客户端，先运行 `python3 run.py --check`，再运行 `python3 run.py`，因为更新可能替换已修补的归档。此流程不安装自动更新钩子，切勿强行修补不兼容的结构。

不支持只读镜像和未知归档结构。兼容性取决于具体安装方式，而非仅取决于发行版。

## 备份与恢复

备份和状态保存在 `/var/lib/chatgpt-show-other-devices/`，自定义路径使用独立目录。保留当前及上一个原始归档。

完全退出 ChatGPT 后，在仓库目录运行：

```sh
python3 run.py --restore
```

如果客户端无法启动，可直接从终端恢复，无需打开客户端：

```sh
sudo python3 -I src/repair.py --restore
```

自定义安装须使用相同的 `--source`。仅恢复与当前补丁匹配且校验通过的备份，不会覆盖无关的新版本。测试完成前请保留仓库和备份。

## 可选的 TPM 访问

如果用户无法打开 `/dev/tpmrm0` 导致授权失败，启动器可申请安装可撤销的用户级 `udev` 规则。需要 `acl` 工具和 **254+** 版本的 `udevadm`。这会授权该用户的进程，而非仅授权 ChatGPT，必须单独同意。`--yes` 仅批准界面补丁。

单独撤销 TPM 权限：

```sh
sudo python3 -I scripts/tpm_user_access.py --user "$(id -un)" --restore
```

## 更多信息

[授权排查](docs/authorization-troubleshooting.md) · [实现说明](docs/implementation.md) · [贡献指南](CONTRIBUTING.md) · [安全说明](SECURITY.md)

原有 Debian 打包文件保留在 `packaging/debian/`。

## 许可证

[MIT](LICENSE)。非官方项目，与 OpenAI 无关联，也未获其背书。不分发上游应用文件或账户数据。

感谢 [DiYulin](https://github.com/DiYulin/chatgpt-linux-show-devices) 提供最初实现和可回滚的补丁设计。
