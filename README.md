# moon-foc

[English](./README.en.md)

用 MoonBit 实现的永磁同步电机磁场定向控制（FOC）数值库。项目覆盖坐标变换、SVPWM、PI 抗饱和、电流环、速度环、简化 PMSM 模型、解耦前馈、弱磁和电流采样重构，可在上板前完成控制结构验证、参数整定和边界分析。

本项目是离线控制算法与仿真内核，不直接驱动 ADC、编码器、PWM 或功率器件；真实 I/O 由调用方接入。

## 能力概览

| 类别 | 已实现能力 |
|---|---|
| 数学基础 | Clarke / Park / 反 Park、机械角与电角转换 |
| 调制 | SVPWM 扇区、T1/T2、七段式开关序列、死区补偿、过调制钳位 |
| 控制器 | 离散 PI、条件积分抗饱和、电流环与速度环 |
| 电机模型 | 表贴式 PMSM 简化模型、负载转矩、惯量与粘性阻尼 |
| 高速区 | dq 解耦前馈、母线电压限制、弱磁电流给定 |
| 采样 | 单/双电阻采样窗口判断、不可测相重构 |
| 验证 | 独立 Python 参考、负载扰动指标、四后端测试、浏览器演示 |

## 安装

```sh
moon add Duckweed/moon-foc@0.1.17
```

## 快速开始

运行基础变换和 SVPWM 示例：

```sh
moon run examples/demo --target native
```

核心数值 API 可以独立使用：

```moonbit
let (alpha, beta) = @coord.clarke(1.0, -0.5, -0.5)
let (d, q) = @coord.park(alpha, beta, 0.7)
let (da, db, dc) = @svpwm.duties(alpha, beta, 0.0001, 24.0)

println((d, q))
println((da, db, dc))
```

完整速度闭环示例：

```sh
moon run examples/speed_loop --target native
```

它将速度 PI、电流 PI、dq 电压限制、SVPWM 和 PMSM 模型串联起来，并输出启动和负载阶跃指标。

## 控制链路

典型调用顺序如下：

1. 采集或重构三相电流；
2. Clarke / Park 变换得到 `id`、`iq`；
3. 速度环生成 `iq_ref`，弱磁模块生成 `id_ref`；
4. 电流 PI 与解耦前馈计算 `vd`、`vq`；
5. 按母线电压限制电压矢量；
6. 反 Park 与 SVPWM 生成三相占空比；
7. 仿真时由 PMSM 模型推进电流、转矩和转速。

各模块均可单独调用，便于把库接入已有仿真器或硬件抽象层。

## 主要功能

### SVPWM 与过调制边界

SVPWM 实现六扇区判断、作用时间、零矢量分配和七段式开关序列。在线性区外会沿原方向压缩矢量至六边形边界，避免简单幅值裁剪改变电压方向。

```sh
moon run examples/waveform --target native
```

### PI 抗饱和与环路整定

离散 PI 使用条件积分：输出饱和且误差继续推动饱和时暂停积分，误差反向时允许积分量退出。设计工具可依据电机电阻、电感、采样周期和目标带宽生成电流环参数，并给出离散频率响应和稳定裕度。

```sh
moon run examples/design_report --target native
```

### 电流环、速度环与负载扰动

`simulation` 包提供简化 PMSM、电流闭环和速度闭环。速度控制器采用较慢外环、较快内环的级联结构，示例会分别统计超调、整定时间、负载冲击转速跌落与恢复时间。

```sh
moon run examples/foc_sim --target native
moon run examples/speed_loop --target native
```

固定验证场景中，40 Hz 速度环从静止到 100 rad/s 的整定时间为 `83.5 ms`，超调 `0.48%`；负载阶跃造成 `1.5569 rad/s` 最大跌落，并在 `20.5 ms` 内恢复。20 Hz 对照的跌落为 `3.0678 rad/s`，恢复时间为 `62.6 ms`。

### 解耦前馈与弱磁

dq 前馈补偿交叉耦合和反电动势。弱磁模块在电压达到限制时逐步增加负 `id` 给定，并遵守总电流约束。

```sh
moon run examples/feedforward_loop --target native
moon run examples/weak_flux_loop --target native
```

固定弱磁算例中，高速目标下的稳态速度由无弱磁时的 `137.99 rad/s` 提升到 `156.54 rad/s`。该结果用于回归比较，不代表具体电机和逆变器的硬件性能。

### 电流采样重构

采样模块根据 SVPWM 开关状态和最小采样窗口判断当前可测相，并从两相电流重构第三相。它提供采样可行性和重构结果，不负责实际 ADC 触发。

```sh
moon run examples/sampling_loop --target native
```

### 步长与稳定性扫描

```sh
moon run examples/stability_scan --target native
```

扫描示例比较采样周期、环路带宽和负载变化对显式离散模型的影响，用于找出数值失稳边界，而不是自动证明任意参数组合稳定。

## 独立参考验证

### 电流闭环

```sh
python scripts/check_closed_loop_reference.py
```

独立 Python 模型复算固定电流阶跃轨迹，11 个采样点的当前最大差异为 `5.551e-16`。

### 速度闭环与负载阶跃

```sh
python scripts/check_speed_load_reference.py
```

脚本独立复算 40 Hz 与 20 Hz 两组速度闭环，对比上升、超调、整定、负载跌落和恢复等 16 项指标，容差为 `1.1e-4`。

参考实现使用不同语言和独立计算路径，目的是降低同一实现自证正确的风险；它不等同于 MATLAB/Simulink、HIL 或真实控制板验证。

### Native 控制步性能回归

```sh
python scripts/check_control_step_baseline.py
```

脚本在 release 模式执行固定 30 万步工作负载，包含速度 PI、双电流 PI、前馈、电气模型和机械模型，并取 3 次运行中位数。CI 的 5 秒上限只用于发现数量级性能回退；不同机器的 steps/s 不作为横向性能结论，也不代表 MCU 实时截止期。方法和边界见 [`docs/validation/CONTROL_STEP_BASELINE.md`](./docs/validation/CONTROL_STEP_BASELINE.md)。

## 浏览器演示

```sh
moon build examples/web_demo --target js
python -m http.server 8000
```

打开 `http://127.0.0.1:8000/examples/web_demo/`，可交互查看坐标变换、SVPWM 和闭环波形。

## 构建与测试

```sh
moon fmt --check
moon check --target native --deny-warn
moon test --target native
moon test --target js
moon test --target wasm-gc
moon test --target wasm
pwsh scripts/check-release.ps1
python scripts/check_control_step_baseline.py
```

当前 Native、JS、Wasm-GC、Wasm 均为 `186/186`。测试覆盖变换、调制边界、抗饱和、环路设计、闭环动态、弱磁、采样重构、异常参数和数值回归。

## 已知边界

- PMSM 为简化集中参数模型，使用显式离散积分；
- 未建模磁饱和、铁耗、齿槽转矩、逆变器非线性和器件开关暂态；
- 未提供位置或速度观测器、无传感器启动和四象限完整策略；
- 弱磁是受电压与电流约束的工程近似，未实现 MTPA / MTPV 全局优化；
- 不包含实时调度、ADC/PWM 驱动、安全保护和故障诊断；
- 尚无 MATLAB/Simulink、HIL、逆变器或真实电机平台的系统对照。

调用方必须根据目标处理器、采样周期和电机参数重新评估数值稳定性及控制裕度。

## 开源与来源

核心算法为 MoonBit 原生实现。Python 脚本只承担独立数值复算，不参与库运行。公式来源、参数假设和验证记录见仓库文档、脚本及提交历史。

## 许可证

MIT，见 [`LICENSE`](./LICENSE)。
