# ChatGPT Linux：显示“控制其他设备”

[English](README.md) · 简体中文 · [فارسی](README.fa.md) · [Русский](README.ru.md) · [Español](README.es.md)

为兼容的 ChatGPT Linux 桌面客户端恢复 **设置 → 连接 → 控制其他设备** 入口的可回滚补丁。克隆即可运行，无需安装辅助软件包或额外 Python 依赖。

## 工作原理

启动器查找客户端并检查应用身份、JavaScript 结构、文件权限及 SHA-256 完整性。它只修改 `app.asar` 中已知的界面显示判断，保持归档大小与偏移不变；保存并验证原始备份后，以原子替换方式应用补丁。不兼容的安装保持原样。

登录、MFA、设备配对和服务端权限不受修改。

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

客户端更新后请重新运行；此流程不安装自动更新钩子。不支持只读镜像和未知归档结构。兼容性取决于具体安装方式，而非仅取决于发行版。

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

[MIT](LICENSE)。基于 [DiYulin 的原项目](https://github.com/DiYulin/chatgpt-linux-show-devices)。非官方项目，与 OpenAI 无关联，也未获其背书。不分发上游应用文件或账户数据。
