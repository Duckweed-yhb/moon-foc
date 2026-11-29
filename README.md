# moon-foc

[English](./README.en.md)

用 MoonBit 在上板前模拟永磁同步电机的磁场定向控制（FOC）。给定电机参数、目标转速和负载转矩，`simulation.SpeedDrive` 按采样周期输出电流、转矩和转速。

也可以单独使用 Clarke/Park 变换、PI 整定、电流采样重构和 SVPWM 调制。控制器与电机模型只做数值计算，采样和 PWM 输出由调用方接入。

## 安装

在 MoonBit 项目中安装：

```sh
moon add Duckweed/moon-foc@0.1.17
```

仓库自带的 `examples/demo` 也可以不安装包，直接在本仓库运行。


## 快速开始

```moon
// examples/demo/main.mbt
let (alpha, beta) = @coord.clarke(1.0, -0.5, -0.5)   // → alpha=1, beta=0
let (d, q) = @coord.park(alpha, beta, 0.7)            // 按 theta=0.7 rad 旋转
let sector = @svpwm.sector_of(alpha, beta)            // → 1
let (da, db, dc) = @svpwm.duties(alpha, beta, 0.0001, 24.0)  // Vdc=24V, Ts=100us
```

运行自带示例（默认 wasm 后端即可，也可显式指定其它后端）：

```
moon run examples/demo                    # 默认 wasm
moon run examples/demo --target native
moon run examples/demo --target js
```

## 看一眼输出：一个开关周期的三相桥臂时序

数字表看不出「三相什么时候开、开多久」。`examples/waveform` 把一个开关周期的
七段式序列直接画出来：

```
moon run examples/waveform --target native
```

```
=== 线性区 m=0.8, theta=30deg ===
|Vref| = 11.085125168440817 V,  m = 0.8,  sector = 1
duties  a=0.8  b=0  c=-0.8
seq     [0 5e-6][4 2e-5][6 2e-5][7 1e-5][6 2e-5][4 2e-5][0 5e-6]
a  |...######################################################...|
b  |...............##############################...............|
c  |...........................######...........................|

=== 过调制 m=1.5, theta=30deg ===
duties  a=1  b=0  c=-1
seq     [4 2.5e-5][6 2.5e-5][6 2.5e-5][4 2.5e-5]     ← 零矢量段消失，退化为 4 段
```

三件事一眼可查：扇区对不对（`seq` 里是 0→V1→V2→7→…）、七段式是否对称
（首尾两段等长）、三相是否互补（`a` 与 `c` 镜像，`b` 居中）。

约定：

- 幅值不变 Clarke：`alpha = (2/3)(ia - ib/2 - ic/2)`，`beta = (1/√3)(ib - ic)`。
- Park：`d = alpha*cosθ + beta*sinθ`，`q = -alpha*sinθ + beta*cosθ`。
- SVPWM 占空比以 0 为中心（范围 [-1, 1]）；0 表示 50% 导通时间。
- 线性调制区边界：`|Vref| <= Vdc/√3`；超出后对 T1/T2 按比例缩放，使 `T1+T2 = Ts`——比例保持，所以合成矢量**方向不变**（相位不失真），幅值被压到六边形边上，落在 `[Vdc/√3, 2Vdc/3]`。这是「比例钳位」而非 MPE/顶点保持策略，测试里两条性质都钉住了。
  `modulation_index` 给出 m = |Vref|/(Vdc/√3)，`is_overmodulated` 在 m > 1 时返回 true
  （钳位只保证 T1+T2=Ts，不告诉调用方「已经削顶了」，需要报警/降额时看这两个）。
- 削顶多少可以分方向算：`hexagon_radius(alpha, beta, Vdc)` 给出该方向上的六边形边界幅值（扇区轴线恰为 `Vdc/√3`，顶点方向为 `2·Vdc/3`），`project_to_hexagon` 保持方向把矢量压到边界，`clipping_ratio` 给出被削掉的幅值比例。比例钳位与这条几何落在同一个幅值上，测试里用「投影后再算 `action_times`，T1+T2 刚好等于 Ts」互证。**模式 II**（幅值保持、相位压缩与顶点保持段）需要跨基波周期维护角度状态，本库没做，这里只有保持相位的削顶 - 同一个幅值在扇区轴线方向会被削、在顶点方向不会。`examples/design_report` 末尾打印这组边界读数：`Vdc = 48 V` 时内切圆 27.7128 V、顶点 32 V，30 V 的矢量在 0° 方向不削顶、在 30° 方向被削 7.62%、投影后幅值 27.7128 V。
- 角度：`mechanical_to_electrical(mech, p)` 给出电角度；`electrical_to_mechanical(elec, p)`
  是**周期意义下**的逆，输出落在 `[0, 2π/p)`，满足往返后回到同一个电角度。
- 第二条调制路径：`duties_from_voltages(va, vb, vc, Vdc)` 用载波法（零序注入 `(vmax+vmin)/2`）
  算占空比，与 `duties(α, β)` 在 **`m ≤ 1`** 内数值一致（实测偏差 1e-15），超出后
  饱和到 ±1 而不是外推。**不是 1.1547**：载波法的峰值占空比恰好等于 m
  （注入后峰值相值 `√3·Vm/2`，除以 `Vdc/2` 得 `√3·Vm/Vdc = m`），所以 m=1 就开始削顶；
  `duties` 在 `T1+T2 > Ts` 即 m>1 开始比例钳位，两条路径的一致性边界就是 m=1。
  过调制区两者策略不同（`duties` 保相位、载波法逐相饱和会失真相位），不要混用。
  两条路径互证：任一条改了扇区映射，另一条立刻报差异。
- 死区补偿：`dead_time_compensation(da, db, dc, ia, ib, ic, td, ts)` 按电流方向加
  `sign(i)·2·td/ts` 并钳位到 ±1（占空比域是 `d ↔ d·Vdc/2` 的相电压，死区丢的伏秒是
  `Td·Vdc`，换回占空比要乘 `2/Vdc`）；三相同号时是共模偏移，线电压不变（测试锁住这条性质）。
- 开关序列：`switching_sequence(sector, t1, t2, ts)` 给七段式的 `(开关状态, 持续时间)` 序列（0→Vk→Vk+1→7→Vk+1→Vk→0），零时长段会被丢掉（过调制边界退化时不会给出零脉冲）；`on_time_of_phase` 把序列折回每相高电平时间——与 `duties` 自洽，测试里两条路径互相校验。手工三步（`sector_of` → `action_times` → `switching_sequence`）最容易把扇区传错，`switching_sequence_of(alpha, beta, ts, vdc)` 是它们的组合入口，输入不合法时返回空数组。
- 输出侧：`phase_voltages(da, db, dc, Vdc)` = duty·Vdc/2；`line_voltages` 给出
  (vab, vbc, vca)，三者之和恒为 0（零序分量的一次差分），观测器与反电势估算用它。

输入校验：

- `check_inputs(alpha, beta, ts, vdc) -> Result[Unit, String]`：四个输入必须全部有限，且 `ts > 0`、`vdc > 0`。
- `duties_checked(...) -> Result[(Double, Double, Double), String]`：同上校验通过再去算占空比；需要区分「算出来就是 0」与「输入不合法」时用它。
- `duties` 本身保持原签名：遇到 `ts <= 0`、`vdc <= 0` 或输入非有限（NaN / Inf）时返回 `(0, 0, 0)`，不返回 NaN——控制环里 NaN 会一路传到 PWM 比较寄存器，故障点离源头很远。

## 电流环 PI

`pi/` 包是 FOC 电流环的「误差 → 电压指令」环节，和调制分开：调制是「电压 → 占空比」的映射，PI 是反馈。

```moon
let iq_pi = @pi.Pi::new(0.5, 20.0, 1.0e-4, -12.0, 12.0)   // kp / ki / dt / 下限 / 上限
let vq = iq_pi.step(iq_ref - iq_meas)
iq_pi.reset()                                              // 切模式 / 重新使能时清积分
```

- 抗饱和用条件积分：输出顶到限幅、且误差还在把它往同方向推时冻结积分器；误差反向就照常积分，退饱和在一个采样步内完成。
- 非有限误差（NaN / Inf）不进入状态，返回当前积分项的限幅值——坏采样不会污染调节器。
- `dt <= 0` 按 0 处理，退化成纯 P。

## 电流环控制器与简化电机模型

`controller/` 把现有环节串成一个逐拍调用的对象：采样三相电流 → Clarke → Park → d/q 双 PI → 反 Park → SVPWM，返回观测 d/q 电流、d/q 电压指令与三相占空比。坐标变换、PI、调制都复用前面的包，本包只做链路编排与内部状态保存。

```moon
let ctrl = @controller.FocController::new(
  2.0, 1000.0,   // d 轴 kp / ki
  2.0, 1000.0,   // q 轴 kp / ki
  1.0e-4, 24.0,  // Ts / Vdc
  -12.0, 12.0,   // 电压指令限幅
)
let (id, iq, vd, vq, da, db, dc) = ctrl.step(ia, ib, ic, theta_e, id_ref, iq_ref)
```

- 任一采样输入非有限时不进 PI 状态，观测值与占空比一并返回零；`reset()` 清空 d/q 两侧积分器。
- `motor/` 是离线仿真用的简化 PMSM 模型：R、Ld、Lq、ψf、极对数参数化，d/q 一阶方程显式欧拉积分，电角速度外部给定；q 轴反电势按磁链 `ψf + Ld·id` 计，负 id 会真的把反电势压下去，弱磁才在仿真里成立。d 轴的 `−ωe·Lq·iq` 交叉项默认关闭，`enable_cross_coupling()` 打开后与完整 d/q 方程一致（用于观察耦合效应）；默认关闭是为了让既有示例与回归读数一字不变。另有 `motor/mechanical.mbt` 的单惯量机械方程（`J·dωm/dt = Te − TL − B·ωm`），把电流算出的电磁转矩积成转速，供速度环用。
- `examples/foc_sim` 在这个简化模型上跑电流环时域步进：静止、iq 给定 2.0 A、id 给定 0 A。本机 native 实测（2026-11-13，工具链 0.1.20261104）：20 ms 内 iq 跟踪到 1.9999975 A，id 保持 0；0.04 s 起 iq≈2.0 A、id=0、稳态 vq≈1.0 V。

```
moon run examples/foc_sim --target native
```

已实现并验证的边界：电流环 d/q 跟踪、电压限幅、PI 抗饱和、简化模型一阶动态、可选 d/q 交叉耦合项（默认关闭）、解耦前馈、速度外环与单惯量机械方程、电压极限下的弱磁给定（稳态近似）、弱磁与速度环的联合仿真。仍未实现（计划外）：无感观测器、四象限运行、真实 I/O 与 FFI。

### 电流环整定

`controller/design.mbt` 回答的是上一节的反问题：手上这台电机，增益取多少。被控对象按一阶 `P(s) = 1/(Ls + R)`，控制器 `C(s) = Kp + Ki/s`，取零极点对消 `Ki/Kp = R/L`，环路增益幅值化为 `|C·P| = Kp/(L·ω)`，交叉频率落在 `ω_c = Kp/(2πL)`、相位裕度 90°。所以带宽可以直接当设计输入：

```moon
let g = @controller.design_current_loop(0.5, 0.002, 800.0)  // R / L / 目标带宽 Hz
// g.kp() → 10.05 V/A, g.ki() → 2513 V/(A·s)，Ki/Kp = 250 = R/L
let fc = @controller.crossover_hz(0.5, 0.002, g.kp(), g.ki())        // → 800 Hz
let pm = @controller.phase_margin_deg(0.5, 0.002, g.kp(), g.ki())    // → 90°
let loss = @controller.delay_phase_loss_deg(fc, 50.0e-6)             // → 14.4°
let after = @controller.margin_after_delay_deg(0.5, 0.002, g.kp(), g.ki(), 50.0e-6)  // → 75.6°
```

理想模型算出的 90° 只是起点，数字实现还有一拍延时（采样 + PWM 更新），相位按 `360·f_c·Ts` 下降。同一组参数把带宽抬到 4 kHz、`Ts = 50 µs`，延时吃掉 72°，在该一拍纯延时近似下剩余 18° —— 这就是「带宽能开到多高」的硬约束。`design_is_usable(..., ts, min_margin_deg)` 按计入延时后的裕度判断，门槛值由调用方按自己的规范给。

`examples/design_report` 把这套流程走完一遍：先打印增益与裕度，再把同一组增益接回 `FocController` + `PmsmModel` 闭环。本机 native 实测（2026-11-14，工具链 0.1.20261104）：R=0.5 Ω、L=2 mH、Ts=50 µs、Vdc=48 V、目标带宽 800 Hz → Kp=10.053 V/A、Ki=2513.3 V/(A·s)、交叉频率 800 Hz、理想裕度 90°、延时损失 14.4°、计入延时 75.6°、45° 门槛下可用；闭环 iq 给定 2.0 A，20 ms 到 1.99999 A，0.2 s 稳态误差 2.2e-16。

```
moon run examples/design_report --target native
```

### 解耦前馈

d 轴和 q 轴在旋转坐标系里不独立：`vd` 里有 `−ωe·Lq·iq`，`vq` 里有 `ωe·(Ld·id + ψf)`。这两项对 PI 都是外部扰动，转速越高越难靠积分器「等出来」。`controller/feedforward.mbt` 按电机参数把它们直接算出来，先与前馈相加再限幅：

```moon
let (vd_ff, vq_ff) = @controller.decoupling_terms(omega_e, ld, lq, psi_f, id, iq)
// ωe=400、Lq=1.2 mH、iq=5 A → vd_ff = -2.4 V
// Ld·id + ψf = 0.0524 Wb → vq_ff = 20.96 V
let (vd, vq) = @controller.apply_feedforward(vd_pi, vq_pi, vd_ff, vq_ff, 48.0)
```

`apply_feedforward` 的限幅针对合成矢量幅值 `sqrt(vd²+vq²)`，上限取 `Vdc/√3`（与 `svpwm` 的线性区同一条边界）；超限时按同一比例缩放两个分量，方向不变 - 单独钳 `vd`、`vq` 会改掉矢量方向，等于让电流环去追一个偏了角的参考。`vdc` 非正或非有限时不限幅，只做相加：母线不知道的时候，限幅等于凭空假设一个边界。任一分量非有限时返回 `(0, 0)`，不把 NaN 加进指令。

运行 `moon run examples/feedforward_loop --target native` 可比较固定转速下的电流响应。两组均启用电机交叉耦合，使用相同的电压矢量限制，d、q 轴 PI 分别按各轴电感整定。iq 从 0 阶跃至 5 A 时，在电角速度 200、400、480 rad/s 下，关闭前馈后首次进入 ±2% 带分别需要 8.81、10.34、10.69 ms，开启前馈后分别为 1.54、1.30、2.74 ms。

边界：前馈用的是模型参数，`Ld`/`Lq`/`ψf` 与实际电机的偏差会直接变成残差；这里没有参数辨识、没有电流预测、也没有把占空比死区算进去，前馈只负责把交叉项与反电动势这两项已知扰动扣掉。

### 速度外环与机械模型

前面几节都停在电流层。`motor/mechanical.mbt` 补上机械方程，`controller/speed.mbt` 在其上做转速 PI，两者串起来才有「速度给 iq 给定、电流环跟 iq」的级联：

```moon
let mech = @motor.MechanicalModel::new(0.002, 0.0005, 4, 0.0)   // J / B / 极对数 / 初速
let te = @motor.electromagnetic_torque(id, iq, ld, lq, psi_f, pole_pairs)
mech.step(te, 1.0, 1.0e-4)   // 转矩 / 负载 / 步长，J·dωm/dt = Te − TL − B·ωm

let g = @controller.design_speed_loop(0.002, 0.0005, 0.3, 40.0)  // J / B / Kt / 带宽 Hz
let sc = @controller.SpeedController::new(g.kp(), g.ki(), 1.0e-4, -8.0, 8.0)
let iq_ref = sc.step(100.0, mech.omega_m())
```

整定口径和电流环不一样：电流环对消电气极点 `R/L`，速度环不对消机械极点。`B/J` 一般只有零点几 rad/s，把它对消掉会让环路退化成纯积分对象，阻尼全压在 `Kp` 上，剩下一个极慢的模态 - 这个数是在 `examples/speed_loop` 里实跑出来的（负载阶跃后 1 s 只回到 98.3 rad/s，iq 已经到稳态值，看着像稳态误差，其实是慢模态没走完），不是纸面推导。改成积分时间常数取带宽的五分之一：`Kp = ω_bw·J/Kt`，`Ki = Kp·ω_bw/5`。

要复用完整级联仿真，在包的 `moon.pkg` 中导入 `Duckweed/moon-foc/simulation`。从静止状态创建驱动模型，每次调用 `step(目标转速, 负载转矩)` 推进一个采样周期。这样可以直接传入自己的负载时间序列。电压和电流给定对应本拍控制指令，转速和电流读数对应本拍积分结束时的状态。

```moonbit
let drive = @simulation.SpeedDrive::new(
  { resistance: 0.5, ld: 0.0008, lq: 0.0012, magnet_flux: 0.05,
    pole_pairs: 4, inertia: 0.002, damping: 0.0005 },
  { vdc: 48.0, dt: 0.0001, current_hz: 400.0, speed_hz: 40.0, iq_limit: 8.0 },
).unwrap()
for i in 0..<20000 {
  let sample = drive.step(100.0, if i >= 10000 { 1.0 } else { 0.0 }).unwrap()
  if i == 19999 { println(sample.omega_m) }
}
```

`examples/speed_loop` 的参数：R=0.5 Ω、Ld=0.8 mH、Lq=1.2 mH、ψf=0.05 Wb、pp=4（Kt=0.3 N·m/A）、J=2e-3 kg·m²、B=5e-4、Vdc=48 V、Ts=0.1 ms、电流环 400 Hz、速度环 40 Hz、iq 给定限幅 ±8 A。d/q 两轴 PI 分别按 Ld/Lq 整定。本机 native 实测（2026-11-18，工具链 0.1.20261104）：

- 0 → 100 rad/s：10% 时刻 8.7 ms，进 ±2% 带 83.5 ms，峰值 100.4753 rad/s（超调 0.48%），iq 给定峰值为 8 A，模型 q 轴电流峰值为 8.0000 A（按四位小数显示）。
- 1.0 s 加 1 N·m 负载：最大跌落 1.5569 rad/s，20.5 ms 回到 ±1% 带。
- 末段 0.2 s 转速稳在 100 rad/s，末拍 iq = 3.5 A（1 N·m / Kt = 3.333 A，再加阻尼项 B·ω/Kt = 0.167 A）。

保持同一电机、负载和 400 Hz 电流环，将速度环带宽降到 20 Hz。此时最大跌速为 3.0678 rad/s，恢复用时 62.6 ms。两组均从施加负载时开始计时，在跌速达到最大值后，转速连续 1 ms 保持在目标的 ±1% 范围内时确认恢复。

```
moon run examples/speed_loop --target native
```

源码中的 `drive.set_cross_coupling(true)` 可同时启用电机的 d 轴交叉项和匹配的解耦前馈。切换保留 PI 状态，`cross_coupling_enabled()` 可核对当前模式。`bandwidth_ratio()` 返回速度环与电流环带宽之比，`bandwidth_ok(0.2)` 可检查是否满足至少 5:1 的调用方设计约束。默认示例使用简化模型。

边界：机械模型是单惯量、摩擦只留线性 `B`、`SpeedDrive::new` 要求 d/q 电感均至少为 1 nH、惯量至少为 1e-12 kg·m²，使控制器整定和被控模型使用相同的参数。`SpeedDrive::step` 对负转速给定返回 Err，并保持控制器与电机状态；机械转速钳非负（不做四象限与反转），欧拉积分步长要调用方自己保证稳定；速度环只有 PI 与输出限幅，没有加速度前馈、没有观测器；弱磁不在速度环内部，由 `field_weakening_id` 外接（见下一节）。示例里的电气模型没有 d/q 交叉项，所以电压前馈只补反电动势一项 - 硬塞 `vd_ff` 等于给模型注入一个它不存在的扰动，读数会假。

### 弱磁给定

转速升到基速以上，`ωe·ψf` 自己就把电压吃满，靠 PI 硬顶只会撞限幅。`controller/field_weakening.mbt` 按稳态电压方程 `vd = −ωe·Lq·iq`、`vq = ωe·(Ld·id + ψf)` 与 `vd² + vq² ≤ Vmax²` 反解 d 轴给定：

```moon
let h = @controller.flux_headroom(600.0, 0.0008, 0.0012, 0.05, 0.0, 27.7128)  // → −0.003812 Wb
let id = @controller.field_weakening_id(600.0, 0.0008, 0.0012, 0.05, 0.0, 27.7128, -8.0)
// → −4.7650 A
```

`flux_headroom = sqrt(Vmax² − (ωe·Lq·iq)²)/|ωe| − ψf`，为正说明还在恒转矩区，`field_weakening_id` 直接返回 0；为负才把 `id = headroom/Ld` 压下去，并钳在 `[id_min, 0]` 内。同一转速带 iq 负载时电压预算更紧：ωe=600、iq=5 A 时 `(ωe·Lq·iq)` 先占掉 3.6 V，弱磁到 −5.2542 A。母线余量不够解方程（`Vmax² − (ωe·Lq·iq)² ≤ 0`）时直接给到电流下限，不去装一个解出来的值。

边界：这里只做稳态近似，没算电阻压降、没算 `di/dt`、没算电流环带宽之外的相位滞后，也不含弱磁区的电流分配优化；`vmax` 取 `Vdc/√3` 时与 `svpwm` 的线性区边界同一条。

### 弱磁联调：速度环带弱磁

前一节只回答「给定转速与 iq，id 该给多少」，`examples/weak_flux_loop` 把它接进速度环：转速给定按 150 rad/s² 的斜率爬到 170 rad/s，q 轴由速度 PI 出，d 轴每拍现算 `field_weakening_id`，电气模型的 q 轴磁链取 `ψf + Ld·id`。同一组参数跑两遍，只切弱磁开关：

```
moon run examples/weak_flux_loop --target native
```

本机 native 实测（2026-11-15，工具链 0.1.20261104）：

- 关弱磁（id 恒 0）：转速爬到 137.99 rad/s 就停住，末段 iq 0.23 A，电压峰值 27.71 V，全程 11150 拍顶在限幅。
- 开弱磁：上限 156.54 rad/s，末段 id −8 A、iq 0.2452 A，电压峰值同样是 27.71 V。
- 上限抬高 18.55 rad/s，即 13.44%；弱磁最深处 id 到 −8 A，正好是 `id_min` 的钳位。
- 末段跟踪：开弱磁 156.54 / 170 rad/s，关弱磁 137.99 / 170 rad/s，两边都没到给定 - 母线只有 48 V，线性区顶部就这么多。

关弱磁的上限与 `Vmax/(pp·ψf) = 27.7128/(4·0.05) = 138.56 rad/s` 对得上，差的一点来自 `R·iq` 压降与矢量限幅；开弱磁后磁链被压到 `0.05 − 0.0008·8 = 0.0436 Wb`，按同一算式上限可到 158.9 rad/s，实测 156.54 同样差在电阻压降上。

模型这一侧也补了一项：`motor/` 的 q 轴方程从 `ωe·ψf` 改成 `ωe·(ψf + Ld·id)`。原来的写法里 id 对反电势没有任何影响，弱磁在仿真里等于空转 - 这一项不加，上面的对比就只是两个一样的数。d 轴仍不含 `−ωe·Lq·iq` 交叉项；`electromagnetic_torque` 另外包含 `(Ld−Lq)·id·iq` 磁阻转矩项，所以弱磁深度与实测相比偏乐观。

边界：只做「给定转速 + 电压极限」这一层联调，没有弱磁区的 MTPA / 最大转矩电压比分配、没有电压闭环的 id 跟踪、没有退饱和策略；母线电压与电机参数都由示例常量给出，不是在线辨识的结果。

### 电流采样侧

三相电流瞬时值之和恒为零，所以硬件通常只装两路传感器或两个采样电阻，第三相由软件重构。`controller/sampling.mbt` 把这一步和它的判据都做成函数：

```moon
let ic = @controller.reconstruct_third(1.984, -0.972)          // → -1.012
let r = @controller.zero_sequence_residual(1.984, -0.972, ic)  // → 0
// 单/双电阻采样要求该相下管导通时间足够长，否则运放还没建立完 ADC 就转换了
let margin = @controller.sample_window_margin(0.52, 50.0e-6, 1.5e-6)  // → 22.5 µs
let ok = @controller.window_ok(0.88, 50.0e-6, 1.5e-6)                 // → true，余量 4.5 µs
let pairs = @controller.pick_sample_pair((0.52, 0.31, 0.88), 50.0e-6, 1.5e-6)
// → [(0, 1), (0, 2), (1, 2)]，按两相中较小余量降序
```

`pick_sample_pair` 返回空数组表示三相的窗口都不够，这一拍采样应该丢弃，而不是硬取一路噪声。`zero_sequence_residual` 不参与控制，它是排查传感器的第一手信号：偏置、断线、两路不同步都会让三路之和偏离 0，`currents_consistent` 把这层判断按容差写成布尔值。

`FocController::step_from_two_phases(ia, ib, θe, id_ref, iq_ref)` 把重构后的 ic 直接送进一拍电流环，采样相固定为 a/b；真实按窗口挑相时用 `pair_currents(pair, i1, i2)` 先还原成 a/b/c 三相，或直接 `FocController::step_from_pair(pair, i1, i2, θe, id_ref, iq_ref)`。采样相始终由调用方给定，控制器不隐式挑相。相号越界、两相相同、任一路非有限都在入口挡住并返回零元组，不把坏采样当成「电流真的是 0」喂进 PI。

`examples/design_report` 末尾会打印这组读数：三相占空比 `(0.52, 0.31, 0.88)`、`Ts = 50 µs`、最小建立时间 1.5 µs 下，余量分别为 22.5 / 33 / 4.5 µs，优先采样相 `(0,1)`，两相重构 `ic = -1.012`、残差 0。

`examples/sampling_loop` 把两相采样接进闭环：同一台电机、同一组整定增益跑两条轨迹，A 喂三相真值，B 只采两相、按上一拍占空比挑相、第三相重构。本机 native 实测（2026-11-14）：全程 `|iq(三相) − iq(两相)|` 最大值为 0，0.2 s 两边都是 1.9999999999999998 A，采样相切换 1 次（起手 `(0,1)`，稳定后 `(0,2)`），没有任何一拍三相都不满足窗口。给 a 相加 0.02 A 传感器偏置后，iq 落到 1.98845 A（偏离给定 0.01155 A）；此时只采两相的残差恒为 0 - 第三相是算出来的，这个判据看不出单路偏置；再给一路 c 相真值，残差才等于 0.02 A。

```
moon run examples/sampling_loop --target native
```

### 采样步长与数值稳定

`examples/stability_scan` 固定一套按 400 Hz 整定的电流环增益（R=0.5 Ω、L=1 mH、静止、Vdc=24 V、限幅 ±12 V），只改仿真步长，看阶跃响应的超调与调节时间。本机 native 实测（2026-11-21）：

| 步长 | 峰值 | 超调 | 回 ±2% 带 | 末拍误差 |
|---|---|---|---|---|
| 50 µs | 2.0000 A | 0 | 0 | 3.1e-13 A |
| 100 µs | 2.0000 A | 0 | 0 | 8.8e-13 A |
| 200 µs | 2.0000 A | 0 | 0 | 3.3e-12 A |
| 500 µs | 3.1416 A | 57.1% | 4 ms | 3.9e-11 A |
| 1 ms | 8.2301 A | 311.5% | 未回带 | 10 A（持续振荡） |

这组读数说明：显式欧拉模型的可用步长不是只看 `L/R`，还要看闭环增益；同一组增益在 200 µs 以内干净，到 500 µs 出现明显超调，1 ms 直接振荡。`simulation/stability_scan_test.mbt` 把 100 µs、500 µs、1 ms 三段读数钉成回归，改 PI 或限幅时会立刻看到边界有没有被挪动。

```bash
moon run examples/stability_scan --target native
```

这是离线观察工具，不是选型规则：真实控制器要按开关频率、采样延时与电流纹波另算。

## 浏览器演示（`docs/demo`）

`examples/web_demo` 把整条参数网格算成 JSON 行打印到控制台（`META` 一行整定读数、`DATA` 每行一个面板），`docs/demo/index.html` 截获这些行后画成曲线并配参数滑块。页面里的每个数都由 `controller/` 与 `motor/` 的函数产生，JS 里不重写模型。

参数面板采用预计算网格：构建时计算各档工况，滑块切换已有结果。当前演示未暴露供页面调用的实时求解接口；这是本项目演示的构建选择。

三组滑块：

- 电流环带宽 100 → 1000 Hz，19 档（步 50 Hz）。每档一份 `design_current_loop` 的整定读数（Kp、Ki、相角裕度、计延时裕度），外加 240 拍闭环阶跃响应（iq 给定 0 → 5 A，dt 0.1 ms）。图上另画 200 / 400 / 800 Hz 三条参考线。
- 速度环负载 0.5 → 2.5 N·m，5 档（步 0.5）。每档 20000 拍，转速与 iq 两张图共用同一个滑块。2.5 N·m 这一档超过 iq 8 A 对应的转矩能力（约 2.4 N·m），转速在负载投入后持续下滑，读数按超限用橙色标注。
- 弱磁 iq 2 → 8 A，7 档（步 1 A）。每档给出 id 给定与电压余量随电角速度 300 → 900 rad/s 的曲线，另附一条 iq = 5 A、id 下限 −8 A 的对比线。基速由余量过零点线性插值得到。

```
pwsh -File scripts/build-demo.ps1      # 构建 js 产物并复制到 docs/demo
python -m http.server 8765             # 仓库根目录执行，然后打开 http://127.0.0.1:8765/docs/demo/
```

产物与页面同目录且不依赖 CDN，直接双击 `docs/demo/index.html` 也能看。全量网格在 node 下跑完约 127 ms，页面加载没有可感知的等待。档数写在 `examples/web_demo/main.mbt` 的扫掠范围和页面的滑块范围两处，改档数要同时改。GitHub Pages 托管需要在仓库设置里把 `docs/` 设为发布源，这一步不在仓库内。
## 测试

### 独立闭环参考

`scripts/check_closed_loop_reference.py` 不导入 MoonBit 库，按文档给出的离散 PI、条件积分和零速 q 轴 RL 方程独立重算 `examples/foc_sim` 的 0.2 s 电流环轨迹，再与 MoonBit 输出的 10 个采样点和终值逐项比较：

```bash
python scripts/check_closed_loop_reference.py
```

`scripts/check_speed_load_reference.py` 进一步独立重算速度 PI、电流 PI、简化 PMSM 与单惯量机械方程，对照 40 Hz / 20 Hz 两组速度环的上升、峰值、1 N·m 负载阶跃跌落与恢复、末段转速范围和稳态电流，共 16 个指标：

```bash
python scripts/check_speed_load_reference.py
```

该检查已接入 CI。它验证的是当前简化模型和控制器离散实现的一致性，不等同于真实电机、逆变器或 HIL 验证。

CI 配置包含格式检查、wasm / wasm-gc / js / native 四目标的严格检查、构建与测试，运行 demo、waveform、reject_demo、design_report、foc_sim、speed_loop 六个 native 示例，执行独立 Python 电流环及速度环/负载阶跃对照，并检查发布元数据一致性。四后端本地验证结果见本文开头。

```
moon check --deny-warn --target wasm-gc
moon test --target wasm-gc
# 与 CI 矩阵同口径的另外两个目标：
moon check --deny-warn --target native
moon test --target native
moon check --deny-warn --target js
moon test --target js          # 需要可用 node，CI 上由 runner 提供
```

测试覆盖：Clarke 三相平衡与正逆往返、θ=0 与 θ=π/2 的 Park、Park / 反 Park 往返、六扇区全范围扇区判断、线性区与过调制区作用时间、线性区 T1/T2 与三相占空比的手算绝对基准、占空比范围与各扇区顺序、角度归一化与极对数边界，20 组独立数值夹具（期望值由库外独立算出），PI 单轴调节器的比例 / 积分 / 限幅 / 抗饱和，控制器单拍链路一致性、闭环阶跃跟踪、输出限幅与坏采样隔离，简化电机模型的零电压保持、RL 一阶上升、极对数换算、三相电流和为零、非正极对数与非正电感钳位、q 轴磁链含 `Ld·id`，以及电流环整定的 9 条回归（对消比例、交叉频率落在目标带宽、理想裕度 90°、延时损失换算、可用性判据计入延时、带宽单调性与裕度反向、偏离对消时裕度下降、非法输入钳位、无交叉频率返回 0），以及电流采样侧的 12 条回归（两相重构闭合三相和、非有限采样钳位、传感器一致性判据含非法容差、采样窗口余量随占空比与周期变化、非法窗口配置拒绝、候选采样相排序、三相全窄无候选、两相 step 与三相 step 逐位一致、按相号还原三相电流、坏相号与坏采样作废、任意一对相驱动与三相驱动等价、坏相号不碰 PI 状态），以及过调制几何的 7 条回归（扇区轴线处边界等于内切圆、顶点方向等于 2/3 母线、解析边界与 `action_times` 钳位后的幅值一致、投影保方向且落在边界、线性区投影原样返回、削顶比例在线性区为零且超界为正），以及解耦前馈的 8 条回归（反电动势等于 ωe·ψf 且零速/非有限输入归零、零速前馈为零、前馈项符号与电压方程一致含 id 为负时的 vq_ff、线性区相加原样返回、超限只缩幅值不改方向、母线未知只相加、非有限分量不进指令），以及机械模型的 5 条回归（SPMSM 与凸极转矩换算、转矩驱动加速与断电保持、负载拖低转速、阻尼在 Te/B 处收敛、非法步长与非有限输入钳位、负速钳位与极对数换算），以及速度环的 7 条回归（增益随惯量与带宽、无转矩常数或零带宽返回零增益、惯量钳位、带宽比值判据、输出符号随误差方向、限幅与坏反馈输出为零且不更新积分器、reset 清状态），以及弱磁给定的 6 条回归（基速以下余量为正且 id 给 0、基速以上余量为负并按 headroom/Ld 给出 id、q 轴电流占掉电压预算后弱磁更深、id 钳在电流下限内、母线余量不足直接给下限、零速/零母线/零电感与非有限输入返回 0），以及电压矢量限幅的 4 条回归（限幅保方向且模长不超上限、限幅后的合成电压不进过调制区、旧逐轴限幅在同样误差下合成矢量越过线性边界、矢量饱和时回算积分项使它停住而不再逐拍累积），以及采样步长扫描的 3 条回归（100 µs 下无超调且末拍误差小于 1e-6、500 µs 下峰值越过 2.8 A、1 ms 下振荡但有界）。

## 独立数值夹具

`coord/coord_test.mbt` 与 `svpwm/svpwm_test.mbt` 各含 20 组固定用例，期望值由 `scripts/gen_fixtures.py`（纯 Python、教材公式）独立算出，不取自本库输出。脚本扫描电流幅值 1 / 5 / 10 / 20 A 与 Park 角 0 到 1.9π，因此少量用例落在过调制区，用于锁定 `T1+T2 = Ts` 的钳位行为。

公式若有变更，重新生成打印块：

```
python scripts/gen_fixtures.py
```

数值夹具由 `scripts/gen_fixtures.py` 生成，不依赖 MATLAB 即可复现；同参数的 MATLAB / Simulink 模型可选，不在本仓库内。

## 许可证

MIT © 2026 Duckweed-yhb

来源、第三方参考、测试数据与 AI 使用范围见 [`PROVENANCE.md`](PROVENANCE.md)。

## 测试记录

本地源码验证（2026-11-27）：Native、JS、Wasm、Wasm-GC 四个后端各通过 186/186 项测试，Native 严格编译检查通过。

## 测试依据

Clarke 和 Park 变换通过往返测试核对，SVPWM 使用六个角度点验证扇区选择。
