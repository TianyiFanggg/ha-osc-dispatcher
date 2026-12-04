# OSC Dispatcher v0.1.0

独立的 Home Assistant 集成：**收到指定 OSC 消息，就执行你配置的 HA 动作。**

## 安装

推荐通过 HACS / Marketplace 安装：

1. [点此添加仓库](https://my.home-assistant.io/redirect/hacs_repository/?owner=TianyiFanggg&repository=ha-osc-dispatcher&category=integration)。
2. 或在 HACS 自定义仓库中添加 `https://github.com/TianyiFanggg/ha-osc-dispatcher`，类型选 **Integration**。
3. 搜索 **OSC Dispatcher** 并下载，随后重启 Home Assistant。
4. 在 **设置 → 设备与服务 → 添加集成** 中添加 **OSC Dispatcher**。

这是 HACS 自定义仓库，尚未进入默认收录列表。

手动安装：

1. 解压 `OSC_Dispatcher_v0.1.0.zip`。
2. 把里面的 `custom_components/osc_dispatcher` 整个文件夹复制到 HA 的
   `/config/custom_components/osc_dispatcher`。
3. 检查文件路径应为 `/config/custom_components/osc_dispatcher/manifest.json`，不要多套一层文件夹。
4. 重启 Home Assistant。
5. 打开 **设置 → 设备与服务 → 添加集成**，搜索 **OSC Dispatcher**。
6. UDP 端口默认 **9000**。发送端填写 HA 的局域网 IPv4 地址和这个端口。

这是集成，不需要在加载项商店安装，也不需要 Node-RED。
后续可以通过 HACS 获取仓库发布的新版本。

## 例一：OSC 打开 Art-Net

HA DMX Link 当前代码已提供名为 **Art-Net Enable** 的开关，可以直接调用。

1. 进入 **OSC Dispatcher → Configure → Add trigger**。
2. Name 填 `Art-Net On`。
3. OSC address 填 `/artnet/on`。
4. When to trigger 根据发送端选择：
   - 消息不带参数：`Every message`。
   - TouchOSC 按钮按下发送 `1`、松开发送 `0`：`Argument > 0 (button press)`。
5. Argument index 保持 `0`，Cooldown 保持 `300`，Enabled 勾选。
6. 下一步使用 HA 原生动作编辑器，添加 **Switch: Turn on**，选择 HA DMX Link 的 **Art-Net Enable**。
7. 保存。发送 `/artnet/on` 或 `/artnet/on 1`，具体取决于第 4 步选择的模式。

关闭 Art-Net 同样配置 `/artnet/off`，动作选 **Switch: Turn off**。
开关的真实 entity ID 由你在选择器中选定，不需要猜名字。
HA DMX Link 的 **Blackout** 是另一个独立开关。

## 例二：OSC 触发场景

新建一个触发器：

| 设置 | 内容 |
| --- | --- |
| Name | Evening scene |
| OSC address | `/scene/evening` |
| When to trigger | 无参数选 Every message；按钮按下选 Argument > 0 |
| Actions | Scene: Activate，选你的场景 |

如果希望场景接管灯光，可以在同一个触发器中按顺序放两个动作：

1. 关闭 **Art-Net Enable**。
2. 激活指定场景。

这种动作顺序由你配置，插件不会自动关闭 Art-Net，也不会改变 DMX patch。

## 一个地址，按参数切换场景

也可以复用 `/scene/select`：

| OSC 消息 | 匹配设置 | 动作 |
| --- | --- | --- |
| `/scene/select 1` | Argument equals，Expected value = `1` | 场景 A |
| `/scene/select 2` | Argument equals，Expected value = `2` | 场景 B |
| `/scene/select "evening"` | Argument equals，Expected value = `"evening"` | 晚间场景 |

每行创建一个触发器。Argument index 从 **0** 开始。
Expected value 使用 JSON 标量：字符串要带双引号，数字不用。

## 查看消息与学习地址

先从 TouchOSC、TouchDesigner 或 QLab 发一个消息，然后打开：

**Configure → Recent messages / Learn address**

- 选择 `Refresh messages` 并提交，刷新最近消息和执行结果。
- 选择收到的某一条消息并提交，创建触发器时会自动填入它的地址。
- 查看 `completed` / `failed`，区分动作是否执行完成。
- `suppressed` 表示消息被冷却时间或“动作仍在运行”规则抑制。

这里是手动刷新的消息快照。最近记录只保存在内存，重启或保存配置重新加载后会清空。
触发器配置会保留。

## 编辑与删除

- **Edit trigger**：修改地址、匹配条件、动作或 Enabled 状态。
- **Delete trigger**：删除该映射；目标场景、脚本和设备不会删除。
- **Listener settings**：修改端口或可选的来源 IP 白名单。

保存配置会重新启动该监听器，并取消当时尚未完成的动作序列。
同一触发器的动作正在运行时，新消息不会重复启动或排队。

## 已验证的范围

已在 Home Assistant Core **2026.2.3** 下进行真实 UDP 与 HA 动作运行测试。
尚未安装到你的 HA，也没有在你的灯光或 Art-Net 系统上做现场测试。
测试清单和源码包含在安装包内。

第一版支持 IPv4 UDP、精确地址匹配、OSC bundle 到达即处理。
它不执行 bundle 的未来时间戳调度，不支持通配地址。

## 排查

- 找不到集成：检查目录层级和 `manifest.json`，重启后刷新浏览器。
- 无消息：检查 HA IP、UDP 端口、发送端网络，以及来源白名单。
- 有消息但不触发：地址区分大小写；检查参数类型、索引、Enabled 和匹配模式。
- 触发失败：看最近执行记录中的错误，检查动作目标和服务是否存在。
- Art-Net 已打开但灯没变化：检查 HA DMX Link 自己的输入信号、patch 和 Blackout 状态。

