///|
/// 固定工作负载：30 万个速度环 + 双电流环 + PMSM + 机械模型控制步。
///
/// 该程序只提供同版本纵向性能回归输入，不代表 MCU 实时截止期，也不替代
/// HIL/真实控制板测试。输出末态用于防止基准悄悄退化为空循环。
fn main {
  let steps = 300000
  let drive = @simulation.SpeedDrive::new(
    {
      resistance: 0.5,
      ld: 0.0008,
      lq: 0.0012,
      magnet_flux: 0.05,
      pole_pairs: 4,
      inertia: 0.002,
      damping: 0.0005,
    },
    { vdc: 48.0, dt: 1.0e-4, current_hz: 400.0, speed_hz: 40.0, iq_limit: 8.0, },
  ).unwrap()
  let mut checksum = 0.0
  for i in 0..<steps {
    let load = if i % 20000 >= 10000 { 1.0 } else { 0.0 }
    let target = if i % 30000 >= 15000 { 120.0 } else { 100.0 }
    let sample = drive.step(target, load).unwrap()
    checksum = checksum + sample.omega_m * 1.0e-9 + sample.iq * 1.0e-8
  }
  println(
    "CONTROL_BENCH steps=" +
    steps.to_string() +
    " checksum=" +
    checksum.to_string() +
    " omega=" +
    drive.omega_m().to_string(),
  )
}
