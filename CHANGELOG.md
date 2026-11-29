# Changelog

本项目遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 与语义化版本。

## [Unreleased]

- 新增 `scripts/check_speed_load_reference.py`：用独立 Python 离散模型重算 40 Hz / 20 Hz 速度闭环与 1 N·m 负载阶跃，对照 MoonBit 输出的 16 个响应指标，并接入 CI。

- `examples/speed_loop` 直接打印 `SpeedDrive` 保存的带宽比与 5:1 分离检查结果，示例同时验证配置值确实进入级联对象。
- `SpeedDrive::cross_coupling_enabled` 公开当前交叉耦合模式，`bandwidth_ratio` 与 `bandwidth_ok` 让调用方核对级联环路的带宽分离；`step` 文档明确负载转矩可为负，负值表示助力转矩。
- `SpeedDrive::set_cross_coupling` 可在仿真期间一起切换电机交叉项与电压解耦前馈。
- 修复机械角乘极对数溢出时的角度归一化，以及大幅值参考矢量投影至 SVPWM 六边形后方向丢失的问题。

## [0.1.17] - 2026-11-22

### Added

- `PmsmModel` 增加可选的 d/q 交叉耦合项：`enable_cross_coupling()` 打开后 d 轴方程计入 `+ωe·Lq·iq`（即 `−ωe·Lq·iq` 压降移项），`disable_cross_coupling()` 关回去，`cross_coupling_enabled()` 读当前状态。默认关闭，既有示例与 174 项读数保持不变；q 轴方程不用改，其中的 `ωe·Ld·id` 本来就是 d→q 耦合。回归三条：开启后 iq 在 d 轴上拖出电流而同构未开启的 id 恒为 0；用 `decoupling_terms` 的 `vd_ff` 加 `vq_ff + R·iq` 作电压时 id 与 iq 都站住；开关可读可关。
- `motor/moon.pkg` 给黑盒测试单列 controller 依赖（`for "test"`），库本身不新增依赖。
- `examples/stability_scan`：固定 400 Hz 整定增益，扫描 50 µs 到 1 ms 五个步长，打印峰值、超调、回带时间与末拍误差。100 µs 及以下无超调；500 µs 超调 57.1%；1 ms 持续振荡（峰值 8.2301 A）。配套 `simulation/stability_scan_test.mbt` 三条回归钉住 100 µs / 500 µs / 1 ms 三段读数。

- `controller/controller_test.mbt`：矢量限幅的退饱和回归。给定 1.5 A 把合成电压顶到 13.86 V 限幅 200 拍后归零，断言第一拍就回到线性区、随后三拍继续朝零收，钉住回算积分项的恢复速度。

### Changed

- README 中英文、DELIVERY 的测试计数同步为本轮实测：四后端各 181。
- `controller/controller_test.mbt` 的新增回归让四后端测试数从 180 升到 181。

## [0.1.16] - 2026-11-19

### Fixed

- `Pi::step`：Kp 与 Ki 异号且误差足够大时，比例项与积分项相抵成 NaN，此前会把这个 NaN 直接返给电流环。现在检出 NaN 就返回上一个有限积分对应的限幅输出，候选积分为无穷时也不写积分。回归用 `kp = 1e200`、`ki = -1e200` 从积分 3.0 起步，断言多拍后积分仍是 3.0。
- `SpeedDrive::step` 拒绝负转速给定：单向模型下反转指令此前会被机械方程的零速钳制吞掉，返回一个看着正常的样本。现在直接报错，回归把它插进重放场景，断言后续采样仍可复现。
- `SpeedDrive::new` 增加参数下限：Ld、Lq 低于 1e-9 H 或惯量低于 1e-12 kg·m² 直接拒绝。底层 plant 会把更小的值钳到下限，用未钳制的参数整定等于按另一台电机设计增益。

### Changed

- `examples/speed_loop` 的稳态读数改从同一份 `SpeedResponse` 取，补带载稳态 iq 与末段转速范围校核（稳态 iq = (负载 + B·ω) / Kt）。
- README 中英文与 DELIVERY 的测试计数同步为本轮实测：四后端各 174。

## [0.1.15] - 2026-11-19

### Added

- `simulation/SpeedDrive`：速度环 → 电流环 → PMSM 电气模型 → 机械方程的可复用级联仿真。`SpeedDrive::new(params, tuning)` 从静止、空积分器起步，`step(omega_ref, load_torque)` 推进一拍并给出 `DriveSample`（omega_m / id / iq / iq_ref / vd / vq / torque），`omega_m()` 读出当前转速；`MotorParams` 收 R、Ld、Lq、ψf、极对数、J、B，`DriveTuning` 收 Vdc、Ts、两环带宽与 iq 上限。此前同样的级联只在 `examples/speed_loop` 里手写，外部拿不到这个对象。
- `examples/design_report`：前半段按 R、L 与目标带宽整定 d/q 轴增益并给出交叉频率、理想相位裕度、一拍延时的相位损失与实际裕度，后半段把同一组增益接回 `FocController` 在模型上跑时域，看 iq 是否收敛到给定。CI 里跑一遍。

### Fixed

- 弱磁在电压恰好等于极限时（`square == 0`）直接落 `id_min`：此时应当 `id = −ψf/Ld`（headroom 为 0），旧实现把边界当成「预算耗尽」，电流给到下限而电压根本没用满。改成 `square < 0` 才算耗尽，两个函数在边界上一致；补 500 / 600 / 800 rad/s 与上下限的回归。
- `controller/available_flux` 此前直接算 `vmax² − (ωe·Lq·iq)²`：电压上百伏后中间量迅速变大，`sqrt` 之前就可能溢出或下溢。现在先把横向电压按 `vmax/|ωe|` 归一（`transverse / budget`），再用 `√((1−f)(1+f))` 还原，全程量级在 1 附近。
- 电流环整定只按一个电感出增益：`Ld ≠ Lq` 时 q 轴带宽跟着偏。`SpeedDrive` 与 `examples/speed_loop` 现在 d、q 各按自己的电感调 `design_current_loop`。
- `controller` 的设计层与相位裕度计算在 R、L、带宽为 0 或非有限时会产出 NaN / 除零：现在 R 归零、L 取 1e-9 下限、带宽非正直接返回 0 增益，相位裕度同样按安全值算。
- `motor/` 的机械与电气模型不判非有限参数：J、B、ψf 为 NaN 或 Inf 时状态一拍就废，转速还能被积成负值。现在参数与状态先判有限，转速下限钳到 0。
- `Pi` 的抗饱和按误差符号判断：误差反向、积分增量仍在把输出往同一侧推时条件积分不触发，输出继续贴限幅。改成按积分增量的符号判断；`dt == 0` 时增量直接置 0，不再把 NaN 写进积分项。
- `examples/waveform` 把「归一化调制指令」与「桥臂高电平占比」当同一个量打印：过调制区两者差得明显，读数会误导。现在分两行，高电平占比由 `on_time_of_phase / ts` 现算。
- `examples/waveform` 的三相开关波形各按自己的时间起点铺开，叠在一张图上相位对不齐；改为按统一时间轴逐列取中点采样。
- `examples/speed_loop` 用同一个峰值同时统计 iq 给定与模型 iq：响应跟不上给定时看不出差距。现在分成 `iq_ref_peak` 与 `iq_peak` 两个量。

## [0.1.14] - 2026-11-17

### Added

- `controller/FocController::new_limited(...)` 与 `controller/clamp_voltage_vector(vd, vq, v_max)`：d/q 电压按合成矢量幅值限幅，方向不变、只裁模长；`FocController::voltage_magnitude_limit()` 读出当前上限（0 表示不启用）。旧实现只有逐轴 `[v_min, v_max]`，两轴同时顶边时合成到 `√2·v_max`，SVPWM 在过调制区把 T1/T2 整体缩放，而 PI 以为指令原样生效。`pi/Pi` 补 `kp()` 与 `set_integral()`，裁幅时按裁完的指令回算积分项。传 0 或非有限值时退化成旧行为，已有调用方不受影响。
- `examples/web_demo` 与 `docs/demo`：把参数网格算成 `META` / `DATA` 开头的 JSON 行，页面截获后
  画曲线并配三组参数滑块。电流环带宽 100 → 1000 Hz 共 19 档，每档一份整定读数加 240 拍阶跃响应，
  另画 200 / 400 / 800 Hz 参考线；速度环负载 0.5 → 2.5 N·m 共 5 档，转速与 iq 曲线共用滑块，
  2.5 N·m 超出 iq 8 A 对应的转矩能力（约 2.4 N·m），该档按超限标注；弱磁 iq 2 → 8 A 共 7 档，
  每档 id 与电压余量随 300 → 900 rad/s 变化，另附 iq = 5 A、id 下限 −8 A 的对比线。
  曲线由 `controller/` 与 `motor/` 的同一批函数逐拍算出，页面不重写模型，滑块只切档 -
  js 产物无导出、wasm-gc 只导出 `_start`，实时求解在静态页上不成立，所以走预计算网格。
  全量网格在 node 下约 127 ms 跑完。配 `scripts/build-demo.ps1`：构建
  `moon build --target js examples/web_demo`，把 `web_demo.js` 复制到 `docs/demo/`
  并自检页面没有引用 `_build`。
- `controller/feedforward.mbt`：d/q 解耦前馈与电压矢量限幅。`decoupling_terms` 按电压方程
  `vd = R·id + Ld·did/dt − ωe·Lq·iq`、`vq = R·iq + Lq·diq/dt + ωe·(Ld·id + ψf)` 给出
  `(−ωe·Lq·iq, ωe·(Ld·id + ψf))`；`back_emf_voltage` 单独给 `ωe·ψf`；`apply_feedforward`
  把 PI 输出与前馈相加，按合成矢量幅值 `sqrt(vd²+vq²)` 限到 `Vdc/√3`，超限时等比缩放两个
  分量以保持方向（逐轴钳位会改掉矢量角度）；`vdc` 非正或非有限时不限幅，只相加。
  非有限分量一律返回零，不把 NaN 加进电压指令。补 8 条回归：反电动势换算与零速 / 非有限
  输入归零、零速前馈为零、前馈项符号（含 id 为负时 vq_ff 下调）、线性区相加原样返回、
  超限只缩幅值不改方向、母线未知只相加、非有限分量不进指令。
- `examples/feedforward_loop`：加与不加前馈并排跑同一个起步过程（iq 0 → 5 A，Vdc 48 V，
  Ts 10 µs，PI 按 400 Hz 整定），打印进入 ±2% 带的时间与最大偏差。本机 native 实测：
  ωe=200 时 5.95 ms → 1.5 ms、最大偏差 4.999 A → 4.9157 A；ωe=400 时 6.99 ms → 1.51 ms、
  7.0343 A → 4.9357 A；ωe=480 时 7.25 ms → 2.58 ms、8.1312 A → 4.9691 A。末拍都收敛到 5 A，
  PI 积分本来就会消掉稳态误差，差别在瞬态。
- `motor/mechanical.mbt`：单惯量机械模型 `MechanicalModel`，按
  `J·dωm/dt = Te − TL − B·ωm` 显式欧拉积分；`electromagnetic_torque` 按
  `1.5·pp·(ψf·iq + (Ld − Lq)·id·iq)` 换算电磁转矩（SPMSM 凸极项自带）。`J` 非正夹到 1e-12、
  负阻尼按 0、非正极对数按 1，转矩或步长非有限返回 0，转速钳非负。补 5 条回归。
- `controller/speed.mbt`：速度外环。`design_speed_loop` 从 `J`、`Kt` 与目标带宽整定
  `Kp = ω_bw·J/Kt`、`Ki = Kp·ω_bw/5`；`speed_bandwidth_ok` 检查速度环与电流环的带宽比值；
  `SpeedController` 是带输出限幅的转速 PI（限幅自动排序，坏反馈输出零且不更新积分器，
  `reset()` 清状态）。整定口径不对消机械极点 `B/J`：`B` 很小时对消会留下 ωn/(2ζ) 量级的
  慢模态，负载阶跃后要几秒才回位，改成积分时间常数取带宽的五分之一。补 7 条回归。
- `examples/speed_loop`：速度环 → 电流环 → 电气模型 → 电磁转矩 → 机械方程的级联仿真
  （J=2e-3、B=5e-4、Kt=0.3、Vdc=48 V、Ts=0.1 ms、电流环 400 Hz、速度环 40 Hz、iq 限幅 ±8 A）。
  本机 native 实测：0 → 100 rad/s 的 10% 时刻 8.7 ms、进 ±2% 带 83.5 ms、峰值 100.4662 rad/s；
  1.0 s 加 1 N·m 负载最大跌落 1.5511 rad/s、20.5 ms 回带；末段稳在 100 rad/s、末拍 iq 3.5 A。
- `controller/field_weakening.mbt`：电压极限下的弱磁给定。`flux_headroom` 按
  `sqrt(Vmax² − (ωe·Lq·iq)²)/|ωe| − ψf` 算 d 轴磁链余量，`field_weakening_id` 在余量为负时
  给 `headroom/Ld` 并钳在 `[id_min, 0]`；母线余量不足解方程时直接给电流下限，非有限输入
  一律返回 0。实测口径（Ld 0.8 mH、Lq 1.2 mH、ψf 0.05 Wb、Vmax 27.7128 V）：ωe=400 时余量
  +0.0193 Wb、id 给 0；ωe=600 时 −4.7650 A；同转速带 iq=5 A 时 −5.2542 A；id_min 收到 −3 A
  时候选值停在 −3 A。补 6 条回归。
- 测试数 125 → 133 → 145 → 151。

- `controller/`：逐拍调用的 FOC 电流环控制器对象 `FocController`，链路为
  采样电流 → Clarke → Park → d/q 双 PI → 反 Park → SVPWM；复用 coord / pi / svpwm，
  内部保存上一拍观测值与电压指令；非有限采样不进 PI 状态，`reset()` 清空两侧积分器。
  补 6 条测试：单拍链路一致性、闭环阶跃跟踪（iq 收敛到给定、id 压到近零）、
  电压限幅、抗饱和、坏采样隔离、复位。
- `motor/`：离线仿真用简化 PMSM 电气模型，参数含 R / Ld / Lq / ψf / 极对数，
  d/q 一阶方程显式欧拉积分，电角速度外部给定；补 5 条测试：零电压保持、
  RL 一阶上升到 v/R、极对数换算与角度推进、三相电流和为零、坏电压 / 非正 dt 保持状态。
- `examples/foc_sim`：简化模型上的电流环时域步进示例，打印 d/q 电流与电压指令轨迹。
- 测试数 84 → 95。

- `examples/reject_demo`：把每条输入拒绝路径打印出来——非法 `ts`/`vdc`、NaN 参考矢量、
  会平方溢出的 1e200、`vdc = 5e-324`、越界扇区、NaN 时长、零极对数。
  「不返回 NaN」是这个库的承诺，这份输出让承诺可演示。
- `DELIVERY.md`：记录该版本的功能、验证方式与模型边界。
- `controller/design.mbt`：电流环整定。从电机的 R / L 与目标带宽算 d/q 轴 PI 增益，
  依据零极点对消 `Ki/Kp = R/L`，此时环路增益幅值 `|C·P| = Kp/(L·ω)`，交叉频率恰为
  `Kp/(2πL)` 且相位裕度 90°；再按一拍延时把相位损失 `360·f_c·Ts` 扣掉，给出数字实现
  真正拿到的裕度。公开 `design_current_loop`、`crossover_hz`、`phase_margin_deg`、
  `delay_phase_loss_deg`、`margin_after_delay_deg`、`design_is_usable`，非法输入
  （负带宽、NaN、非正电感、负电阻）各有钳位口径，不产出 NaN 增益。补 9 条回归：
  对消比例、交叉频率落在目标带宽、理想裕度 90°、延时损失换算、可用性判据计入延时、
  带宽单调性与裕度反向、偏离对消时裕度下降、非法输入钳位、无交叉频率返回 0。
- `examples/design_report`：整定报告示例。先打印增益、交叉频率、理想裕度、延时损失与
  计入延时后的裕度，再把同一组增益接回 `FocController` + `PmsmModel` 闭环，验证
  `iq` 按设计收敛到给定值（本机 native 实测 800 Hz 整定、20 ms 时 `iq = 1.99999`，
  0.2 s 时稳态误差 2.2e-16）。
- `controller/sampling.mbt`：电流采样侧。三相电流瞬时和为零，硬件只装两路传感器时第三相
  由 `reconstruct_third(ia, ib) = -ia - ib` 重构；`zero_sequence_residual` 给出三路之和，
  作为传感器偏置、断线、采样不同步的第一手信号，`currents_consistent` 按容差判一致性。
  采样窗口按 `(1 - duty)·Ts - min_window` 给余量（占空比先钳到 `[0, 1]`，非正周期或负窗口
  直接判失败），`window_ok` 给布尔判据，`pick_sample_pair` 按两相中较小余量降序给出可用相
  对，空数组表示这一拍应该丢弃采样。另加 `FocController::step_from_two_phases`，把重构后的
  三相直接送进一拍电流环，采样相由调用方决定，不在控制器里隐式挑相。按窗口换相的场景用
  `pair_currents(pair, i1, i2)` 把两路采样按相号还原成 a/b/c，或直接
  `FocController::step_from_pair(pair, i1, i2, ...)`：相号越界、两相相同、任一路非有限都在
  入口挡住并返回零元组，不能交给 `step` 的「零电流」分支——那一支只拦非有限输入，全零是
  合法测量值，会带着上一拍积分继续算，等于把坏采样当成「电流真的掉到 0」。补 12 条测试：
  重构闭合、非有限输入钳位、传感器一致性（含非法容差）、窗口余量随占空比与周期变化、
  非法配置拒绝、候选相排序、三相全窄无候选、两相 step 与三相 step 逐位一致、按相号还原
  三相电流、坏相号与坏采样作废、任意一对相驱动与三相驱动等价、坏相号不碰 PI 状态。
- `examples/design_report`：整定报告末尾加采样侧读数，打印同一拍三相占空比的窗口余量、
  优先采样相，以及两相重构的第三相与残差。
- `examples/sampling_loop`：两相采样闭环示例。同一台电机、同一组整定增益跑两条轨迹，
  A 喂三相真值，B 只采两相、按上一拍占空比挑相、第三相重构，逐步对比 q 轴电流，并给出
  采样相切换次数与「三相都不满足窗口」的拍数。本机 native 实测：全段
  `|iq(A) − iq(B)|` 最大值为 0，0.2 s 两边都收敛到 1.9999999999999998 A，采样相切换 1 次；
  a 相加 0.02 A 传感器偏置后 iq 落到 1.98845 A（偏离给定 0.01155 A），只采两相时残差恒为
  0（第三相是算出来的，这个判据看不出单路偏置），另有一路 c 相真值时残差才等于 0.02 A。
- `svpwm/overmod.mbt`：过调制几何边界。`action_times` 的比例钳位等价于「保持方向、把幅值压到六边形边界」，此前只能靠读数判断削没削，没有定量依据。新增
  `hexagon_radius(alpha, beta, vdc)`（该方向上的边界幅值：扇区轴线恰为 `Vdc/√3`，顶点方向
  `2·Vdc/3`，解析式 `(Vdc/√3)/cos(π/6 − φ)`）、`project_to_hexagon`（保方向压到边界）、
  `clipping_ratio`（削掉的幅值比例）。补 7 条回归：轴线处等于内切圆、顶点处等于 2/3 母线、
  解析边界与钳位后实际幅值一致（投影后再算 `action_times`，T1+T2 恰为 Ts）、投影保方向、
  线性区投影原样返回、削顶比例在线性区为零且超界为正。**未实现模式 II**：幅值保持、相位压缩
  与顶点保持段要跨基波周期维护角度状态，不在纯函数范围内，CHANGELOG 与 README 都写明。
- `examples/weak_flux_loop`：弱磁与速度环的联合仿真。转速给定按 150 rad/s² 爬到 170 rad/s，
  q 轴由速度 PI 出，d 轴每拍现算 `field_weakening_id`，同一组参数跑「关弱磁 / 开弱磁」两遍。
  本机 native 实测（2026-11-15，工具链 0.1.20261104）：关弱磁上限 137.99 rad/s，开弱磁
  156.54 rad/s，抬高 18.55 rad/s（13.44%）；弱磁最深处 id 命中 `id_min` 的 −8 A，末段
  iq 0.2452 A，电压峰值两遍都是 27.71 V。关弱磁的上限与 `Vmax/(pp·ψf) = 138.56 rad/s`
  对得上，差的一点来自 `R·iq` 与矢量限幅。示例同时写明边界：没有 MTPA / 最大转矩电压比
  分配、没有电压闭环的 id 跟踪、没有退饱和策略。
- `motor/`：q 轴反电势从 `ωe·ψf` 改为 `ωe·(ψf + Ld·id)`。旧写法里 id 对反电势没有任何
  影响，弱磁在仿真里等于空转。补一条回归锁住这一项：先把 id 拉到 4 A，再给 ωe = 400 rad/s、
  vq 置零，稳态 iq 等于 `−ωe·(ψf + Ld·id)/R`。d 轴仍不含 `−ωe·Lq·iq` 交叉项，转矩仍是
  `1.5·pp·ψf·iq`（表贴近似），弱磁深度因此比实测偏乐观。
- 测试数 151 → 152。

### Fixed

- 矢量饱和下的积分 windup：两轴各自都没顶到自己的限幅、合成矢量却已经被 SVPWM 裁掉时，条件积分不会触发，积分项照常积累。回归里同一组输入跑 200 拍，旧路径积分项随拍增长、调制比大于 1，新路径积分项停住、调制比不超过 1。计数 152 → 156（四后端一致）。
- **死区补偿量纲差 2 倍**：本包的占空比域是 `d ↔ d·Vdc/2` 的相电压（见 `phase_voltages`），死区丢掉的伏秒是 `Td·Vdc`，平均电压误差 `(Td/Ts)·Vdc`，换回占空比要乘 `2/Vdc`，即 `Δd = 2·Td/Ts`。旧实现是 `Td/Ts`，只补了一半，而测试把 `0.005` 一起写进了期望值，等于把错误锁住。**这是行为变更**：同一组电流/死区下补偿量翻倍。
- `duties` / `duties_from_voltages` 在极端但有限的输入下会返回 NaN：入口的 `finite` 只看得见原始输入，`alpha²` 在 `|alpha| > 1.34e154` 时已溢出成 Inf、`vdc` 极小时 `√3·ts/vdc` 也会溢出，再乘 0 就是 NaN。README 承诺「不返回 NaN」，现在两条路径都加了最终守卫（结果非有限则返回零矢量）。
- `angle/normalize_angle` 会返回恰好 `2π`：`-1e-17 + 2π` 在 double 里正好等于 `2π`，违反自己写的 `[0, 2π)`。极小负角是「两个接近的量相减」「编码器零位残差」的常见产物，调用方按 `floor(θ/(π/3))` 查扇区表会得到索引 6。
- `svpwm/switching_sequence`：① 「超时」判据用绝对容差 `1e-18`，而比例钳位后 `t1+t2 = ts·(1±1e-16)`，`ts ≥ 0.01 s` 时合法的过调制输入会被判非法、返回空数组，现在改成相对容差；② NaN 时长为被当成「零时长段」丢掉，返回一个段数合理、总时长等于 Ts 的假序列，现在直接返回空数组。
- `dead_time_compensation` 的 NaN 出口：`td`/`ts` 为 NaN 时穿过 `<= 0` 检查。
- `check_inputs` 的上界不敌平方溢出：`alpha² + beta²` 会先平方，`|alpha| > √DBL_MAX ≈ 1.34e154` 时平方已溢出成 Inf，而入口只判「是不是 Inf」，于是 `duties_checked` 会把一个只能兜底返回零矢量的输入报成 `Ok`。现在按「能安全平方」的范围挡（参考矢量与 ts/vdc 都限 1e154，vdc 另设 1e-300 下界）。

### Changed

- README 的「两条调制路径在 `m ≤ 1.1547` 内一致」是错的，真实一致性边界是 `m ≤ 1`：载波法的峰值占空比恰好等于 m，`m=1` 就开始削顶；`duties` 也是在 `m>1` 开始比例钳位。过调制区两者策略不同（一个保相位、一个逐相饱和），已写明不要混用。

## [0.1.13] - 2026-11-11

### Added

- `svpwm/switching_sequence_of`：从 `alpha/beta` 直接得到七段式开关序列，内部串起 `sector_of` → `action_times` → `switching_sequence`。手工三步最容易在扇区参数上传错、或漏掉输入校验；组合入口在非有限值 / `ts`、`vdc` 非正时返回空数组。3 条测试：与手工三步逐位一致、非法输入返回空、过调制同样钳位且总时长等于 Ts。

### Changed

- 测试数 74 → 77。

### Added

- `svpwm/overmodulation_test.mbt`：过调制钳位的性质测试。由作用时间反推合成矢量，断言两条隐含承诺：① 比例缩放保持 `t1:t2`，所以合成矢量方向与参考方向一致（相位不失真，误差 < 1e-9）；② 钳位后幅值落在内切圆 `Vdc/√3` 与外接圆 `2Vdc/3` 之间——低于内切圆说明压过头，高于外接圆说明没钳住。另外在线性区断言合成幅值等于参考幅值。

### Changed

- 测试数 72 → 74。

### Fixed

- `svpwm/switching_sequence` 丢掉零时长段：过调制边界（t0=0）或扇区边界（t1/t2=0）时七段式会退化，旧实现仍返回 7 段、其中若干时长为 0，下游照写就是一个零长度脉冲。现在返回的每一段时长都大于 0（过调制边界退化为 4 段：Vk、Vk+1、Vk+1、Vk）。

### Changed

- 测试数 70 → 72（零矢量段消失、零作用矢量段消失）。

## [0.1.12] - 2026-11-11

### Added

- `svpwm/switching_sequence`：七段式开关序列（0→Vk→Vk+1→7→Vk+1→Vk→0），返回 `(开关状态, 持续时间)`；`on_time_of_phase` 把序列折回每相高电平时间。占空比告诉 MCU「每相导通多久」，序列告诉它「按什么顺序切」，测试用「序列折算的高电平时间 == (duty+1)/2·ts」把两条路径钉在一起。
- 4 条测试：全圆 72 点序列时长之和 == ts、逐相与占空比一致、序列对称且首尾为零矢量、非法扇区/超时返回空。

### Changed

- 测试数 66 → 70。

### Added

- `scripts/check-release.ps1` + CI 的 `release-meta` job：校验 `moon.mod` 的 version、CHANGELOG 最新版本段标题、README 里所有 `<模块>@x.y.z` 与 `Latest x.y.z` 三处一致，并拒绝重复的版本段。发布时漏改任何一处都不会报错，只会让文档慢慢变成谎话；现在它们对不上就红。

## [0.1.11] - 2026-11-11

### Fixed

- `pi/Pi::new` 对写反的输出限幅（`out_min > out_max`）在内部交换：此前会产出一个上下颠倒的限幅区间，输出语义完全不成立。

### Changed

- `examples/demo` 增加 PI 演示：0.1 A 阶跃的三步响应，以及饱和后积分器被冻住（抗饱和）的输出。
- 测试数 65 → 66。

## [0.1.10] - 2026-11-11

### Added

- `pi/` 包：单轴离散 PI 电流调节器（`kp` / `ki` / `dt` / 输出限幅）。条件积分抗饱和——输出顶到限幅且误差继续同向推时冻结积分器，退饱和在一个采样步内完成；非有限误差不进状态。补 7 条单测（纯 P、积分累积、双向饱和、抗饱和、复位、坏采样、dt<=0）。

### Changed

- 测试数 58 → 65。

## [0.1.9] - 2026-11-11

### Fixed

- `svpwm/duties` 与 `svpwm/action_times` 对非有限输入（NaN / Inf）返回零矢量：主入口此前会把 NaN 一路送进 T1/T2 与占空比，控制环拿到 NaN 既不会报错也看不出问题。

### Changed

- 测试数 57 → 58。

## [0.1.8] - 2026-11-10

### Fixed

- `svpwm/phase_voltages` 对非正 / 非有限母线电压返回 `(0,0,0)`：此前 `vdc<0` 会给出负相电压，NaN 会原样穿出去。
- `svpwm/modulation_index` 对非有限输入返回 0 而不是 NaN：NaN 流进比较只会得到 false（"没进过调制"），比显式 0 更难查；需要区分时用 `check_inputs`。

### Changed

- 测试数 56 → 57。
## [0.1.7] - 2026-11-11

### Fixed

- `svpwm/action_times` 扇区越界不再静默算出负作用时间：传 0 或 7 时局部角会落到 `[0, π/3)` 之外，T1/T2 变负而调用方无感。现在扇区不在 1..6 时返回 `(0, 0)`，与「零矢量」同值，需要区分时用 `sector_of` 自行校验。
- `svpwm/dead_time_compensation` 跳过补偿的分支也做钳位：此前 `td<=0` 或 `ts<=0` 时原样返回，越界占空比会漏到下游。

### Changed

- 文档补充输入前提：`duties_from_voltages` 要求输入有限（NaN 会穿过钳位，因为 NaN 比较恒为 false），需要入口校验时用 `check_inputs`。
- 测试数 54 → 56。
## [0.1.6] - 2026-11-10

### Added

- `svpwm/duties_from_voltages`：载波法 SVPWM（零序注入 `(vmax+vmin)/2`），与空间矢量路径 `duties(α, β)` 在 `m ≤ 1.1547` 内数值一致（实测 72 个角度点最大偏差 1e-15），过调制区饱和到 ±1。
- `svpwm/dead_time_compensation`：按电流方向补偿死区，`sign(i)·td/ts`，钳位到 ±1；三相同号时是共模偏移，线电压不变。
- 7 条测试：两条调制路径的等价性（线性区内 72 点、过调制区饱和、零序注入中点对称）、死区补偿符号约定、缺省不补偿、钳位、共模不改变线电压。
## [0.1.5] - 2026-11-10

### Added

- `angle/electrical_to_mechanical`：电角度 → 机械角度（周期意义下的逆，输出落在 `[0, 2π/p)`，往返后电角度不变）；`pole_pairs <= 0` 返回 0。
- `svpwm/modulation_index` 与 `is_overmodulated`：调制比 m = |Vref|/(Vdc/√3) 与是否削顶。此前钳位只保证 T1+T2=Ts，调用方无从判断「已经进入过调制」。
- `svpwm/phase_voltages` 与 `line_voltages`：占空比 → 相电压 / 线电压，供观测器与反电势估算使用；线电压三者之和恒为 0。
- 6 条不变量测试：全圆 360 点占空比落在 [-1,1]、过调制区 T1+T2 ≤ Ts、扇区边界占空比连续、调制比边界 m=1、线电压和为零、电角度往返。

## [0.1.4] - 2026-11-10

### Added

- `svpwm/check_inputs`：校验 alpha / beta / ts / vdc 全部有限且 `ts > 0`、`vdc > 0`，不合法返回结构化 `Err`。NaN 判定用 IEEE 754 的 `x != x`、无穷用 `|x| > 1e308`，跨 wasm-gc / js / native 语义一致。
- `svpwm/duties_checked`：校验后再算占空比，让调用方能区分「算出来就是 0」与「输入不合法」。补 5 条单测（正常点、ts=0 / vdc=0 / 负 ts、NaN / Inf、退化输入返回零而非 NaN）。
- `duties` 对 `ts <= 0` 或 `vdc <= 0` 返回 `(0, 0, 0)`：此前会在 `2*T_on/Ts` 处产生 inf/NaN。

### Changed

- CI 从「只跑 wasm-gc」扩成矩阵：`wasm-gc` / `js` / `native` 三个目标各自 `check --deny-warn` + `build` + `test`，另加一个 job 用 `moon run examples/demo --target native` 把「可运行示例」变成 CI 事实。本包无 C FFI，三个目标行为应一致，逐个跑是让「跨后端可用」可验证而非声明。
- README 测试口径订正：此前写「33 passed」，实际已是 36 个用例（0.1.3 加的极对数边界与负角度归一化）；同时删掉「native / js 不属于 CI」的旧说法。本机 2026-11-10 复跑 native 36/36、wasm-gc 36/36；js 因本机没有可用 node，测试交给 CI。
- `examples/demo` 补极对数换算（机械角 0.1 rad × 32 极对 → 3.2 rad），覆盖 `angle/` 包；此前 demo 只用到 Clarke / Park / SVPWM。

## [0.1.3] - 2026-11-10

### Added

- `angle/` 补极对数边界（`pole_pairs = 0`）与负机械角度归一化用例；测试数 33 → 36。

### Changed

- `moon fmt` 全仓格式化；CI 增加 `moon fmt --check` 步骤。

## [0.1.2] - 2026-11-09

### Changed

- 英文 README 的夹具措辞与安装版本改成 0.1.2。
- `moon fmt` 全仓格式化；CI 增加 `moon fmt --check`。

## [0.1.1] - 2026-11-09

### Added

- `scripts/gen_fixtures.py`：20 组由 Python 按教材公式独立算出的数值基准，覆盖线性区与过调制区，期望值不取自本库输出。
- 六扇区全覆盖的扇区判断测试，以及 θ=π/6 的 T1/T2 与三相占空比手算绝对值基准。

### Changed

- 测试数 23 → 33；README 的测试命令补显式 `--target`。

## [0.1.0] - 2026-11-08

### Added

- 首次发布：`coord/` 的 Clarke / Park / 反变换，`svpwm/` 的扇区判断、T1/T2 与过调制限幅，`angle/` 的机械角度到电角度换算，`examples/demo`。
