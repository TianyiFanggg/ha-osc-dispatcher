# OSC Dispatcher：参考项目与设计取舍

调研日期：2026-12-04。范围以本次读取的项目 README、源码和官方文档为准。

| 项目 | 已有能力 | 对本项目的参考 |
| --- | --- | --- |
| [zeyus/ha-osc](https://github.com/zeyus/ha-osc) | 接收 OSC；单消息、和弦和序列触发；消息监视/学习；原生 HA 动作；可选直接实体路由 | 采用“显式消息映射到 HA 动作”、内存消息记录、监听器生命周期管理的思路。我们的第一版只做单消息触发。 |
| [noodledostuff/ha-osc-control](https://github.com/noodledostuff/ha-osc-control) | HA 按钮/滑块向外发送 OSC；目标 IP、端口、地址和参数类型配置 | 区分收与发的方向。本项目专注于接收触发，发送端功能不属于 v0.1。 |
| [node-red-contrib-osc](https://flows.nodered.org/node/node-red-contrib-osc) | OSC 数据编码/解码，可与 Node-RED 其他网络节点组合 | 说明协议解析与业务动作可分离；独立 HA 集成可以在 HA 内完成这一链路。 |
| [Node-RED Home Assistant Action node](https://zachowj.github.io/node-red-contrib-home-assistant-websocket/node/action.html) | 调用 HA 动作，选择实体/区域等目标并携带数据 | 使用 HA 自身的动作系统；同一套入口可控制场景、开关、脚本，不为每种设备另造控制协议。 |
| [python-osc](https://python-osc.readthedocs.io/en/latest/dispatcher.html) | OSC 编解码、地址分发、UDP 客户端/服务器 | 使用其 OSC packet 解析器，由 asyncio 管理 UDP；不在 HA 主循环中阻塞等待时间戳。 |

## 最终范围

项目采用独立 HA 集成，定位为“OSC 触发器”。

核心链路：**收到消息 → 精确地址与可选参数匹配 → 冷却/运行状态检查 → 原生 HA 动作序列**。

v0.1 已实现：

- 多个 UDP 监听实例，每个使用不同端口。
- 显式配置触发器；未配置的地址不执行动作。
- 每条规则独立命名、启用/停用、编辑和删除。
- 无参数触发、正数/按下触发、指定参数值触发。
- 冷却时间、动作执行期间避免重入、不积压重复任务。
- HA 原生动作编辑器，可选择真实实体并顺序执行多个动作。
- 最近消息快照、从已收到消息学习地址、执行成功/失败记录。
- 配置持久化、端口冲突检查、卸载和重载清理。

输出 OSC、反馈同步、连续值缩放、推杆/调色、和弦/序列、通配路由和定时调度均未加入此版。

## HA DMX Link 的接口核对

核对了 [HA DMX Link 的 switch.py](https://github.com/TianyiFanggg/ha-dmx-link/blob/main/custom_components/artnet_light_patch/switch.py)
与 strings.json。当前实现提供两个 HA 原生开关：

| 显示名 | 含义 | 可绑定动作 |
| --- | --- | --- |
| Art-Net Enable | 接收器输出启用状态 | `switch.turn_on` / `switch.turn_off` |
| Blackout | 独立的 blackout 状态 | `switch.turn_on` / `switch.turn_off` |

因此 OSC Dispatcher 可以直接通过原生动作编辑器绑定这些开关，无需修改 HA DMX Link。
实际 entity ID 取决于安装历史和重命名，在 HA 中选择，不在代码中硬编码。

## 实现边界

OSC 地址只做精确、区分大小写的匹配。参数等值规则区分布尔、数值和字符串；
数值 `1` 与 `1.0` 可匹配。消息和 bundle 到达即处理，不宣称完整的 OSC 定时语义。
标准依据为 [OSC 1.0 Specification](https://opensoundcontrol.stanford.edu/spec-1_0.html)。

本项目代码为新实现，参考上述公开项目的架构与交互。未将这些项目整体复制或合并。
运行时通过 Home Assistant 安装 `python-osc==1.10.2`；依赖包保留各自许可证。
仓库提供 HACS 元数据和自动验证工作流；第三方许可与参考来源见集成目录的 THIRD_PARTY_NOTICES.md。

