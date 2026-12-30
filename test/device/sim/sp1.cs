// A simulated SP-1 for Renode: the parts of the nRF52840 that the firmware uses, and what is around the chip on the board.
// Written from the nRF52840 product specification, the SP-1 pin list by Tim Knapen, and the measured values in firmware/src/buttons.c.
using System; using System.Collections.Generic; using System.Collections.Concurrent; using System.IO; using System.Linq; using System.Net; using System.Net.Sockets; using System.Text; using System.Threading;
using Antmicro.Renode.Core; using Antmicro.Renode.Logging; using Antmicro.Renode.Peripherals; using Antmicro.Renode.Peripherals.Bus; using Antmicro.Renode.Peripherals.CPU; using Antmicro.Renode.Peripherals.Timers; using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.SP1
{
  // what all parts can see
  public static class Board {
    public static Panel panel; public static Gpio gpio; public static Codecs codecs; public static PowerClock power; public static Nvmc nvmc; public static I2s i2s; public static Usbd usb; public static Wdt wdt; public static Pwm[] pwm = new Pwm[4]; public static Saadc adc; public static Uarte uart; public static Radio radio; public static Counter counter; public static Ppi ppi; public static Emmc emmc;
    public static IMachine machine;
    public static void Sync() { if (machine.SystemBus.TryGetCurrentCPU(out var c) && c is BaseCPU b) b.SyncTime(); }   // the exact time inside a piece of code
    public static List<string> faults = new List<string>();
    public static void Fault(IMachine m, string s) { var t = m.ElapsedVirtualTime.TimeElapsed.TotalSeconds; lock(faults) faults.Add($"{t:F4}s {s}"); Logger.Log(LogLevel.Error, "FAULT at {0:F4} s: {1}", t, s); }
  }
  public class After {                       // do something after a time, exact to the processor clock
    public After(IMachine m, IPeripheral owner, string name) { t = new LimitTimer(m.ClockSource, 64000000, owner, name, 1, Direction.Descending, false, WorkMode.OneShot, true, true); t.LimitReached += () => { var x = a; a = null; x?.Invoke(); }; }
    public void Start(double us, Action x) { Board.Sync(); t.Enabled = false; a = x; t.Limit = (ulong)Math.Max(1, us * 64); t.ResetValue(); t.Enabled = true; }
    public void Stop() { t.Enabled = false; a = null; }
    public bool Busy => a != null;
    LimitTimer t; Action a;
  }
  public abstract class Block : IDoubleWordPeripheral, IKnownSize {
    protected Block(IMachine m) { machine = m; IRQ = new GPIO(); }
    public GPIO IRQ { get; }
    public virtual long Size => 0x1000;
    public virtual void Reset() { Array.Clear(ev, 0, 32); inten = 0; r.Clear(); IRQ.Unset(); }
    public uint ReadDoubleWord(long o) { if (o >= 0x100 && o < 0x180) return ev[(o - 0x100) / 4]; if (o == 0x300 || o == 0x304 || o == 0x308) return inten; return Read(o); }
    public void WriteDoubleWord(long o, uint v) {
      if (o >= 0x100 && o < 0x180) { if (v == 0) { ev[(o - 0x100) / 4] = 0; Update(); } }   /* a program can only clear an event. On a real SP-1, a 1 here does nothing (24 December 2026) */
      else if (o == 0x300) { inten = v; Update(); } else if (o == 0x304) { inten |= v; Update(); } else if (o == 0x308) { inten &= ~v; Update(); }
      else if (o < 0x100) { if (v != 0) Task(o); }
      else Write(o, v);
    }
    protected virtual uint Read(long o) => r.TryGetValue(o, out var v) ? v : 0;
    protected virtual void Write(long o, uint v) { r[o] = v; }
    protected virtual void Task(long o) { }
    protected void Event(int i) { ev[i] = 1; Update(); }
    protected void Update() { bool on = false; for (int i = 0; i < 32; i++) on |= ev[i] != 0 && (inten >> i & 1) != 0; IRQ.Set(on); }
    protected uint R(long o) => r.TryGetValue(o, out var v) ? v : 0;
    protected readonly Dictionary<long, uint> r = new Dictionary<long, uint>(); protected readonly uint[] ev = new uint[32]; protected uint inten; protected readonly IMachine machine;
    protected double Now => machine.ElapsedVirtualTime.TimeElapsed.TotalSeconds;
  }

  // ---------- the front of the SP-1: what a hand does ----------
  public class Panel : Block {
    public Panel(IMachine m) : base(m) { Board.panel = this; Board.machine = m; Battery = 3.9; Unit = 1; Noise = 3; }
    public override void Reset() { }
    static readonly double[] L1 = { 213, 403, 733, 1220, 1812 }, L2 = { 404, 729, 1220, 1820 };
    static readonly string[] N = { "T1", "T2", "T3", "T4", "PLAY", "RDN", "MINUS", "RUP", "PLUS", "FUNC" };
    int down; readonly double[] fader = new double[4]; readonly Random rnd = new Random(7);
    public double Battery { get; set; } public double Unit { get; set; } public double Noise { get; set; } public bool Phones { get; set; } public bool Full { get; set; }
    public bool Usb { get; private set; }
    public void Press(string name) { int i = Array.IndexOf(N, name); if (i < 0) throw new Exception("no button " + name); down |= 1 << i; if (i == 9) Board.power.Wake(1u << 16); }
    public void Release(string name) { down &= ~(1 << Array.IndexOf(N, name)); }
    public void Fader(int i, double p) { fader[i - 1] = p; }
    public bool Function => (down >> 9 & 1) != 0; public bool Held(string name) => (down >> Array.IndexOf(N, name) & 1) != 0;
    public void Plug() { Usb = true; Board.power.Vbus(true); }
    public void Unplug() { Usb = false; Board.power.Vbus(false); Board.usb.Unplugged(); }
    public void Bounce(uint addr) { bool done = false; ((TranslationCPU)machine.SystemBus.GetCPUs().First()).AddHook(addr & ~1u, (c, pc) => { if (done) return; done = true; if (Usb) Unplug(); else Plug(); }); }   // a loose contact: the cable goes out or in again when the chip comes to this place in the program
    static double X(double[] l, int m) { double x = 0; for (int i = 0; i < l.Length; i++) if ((m >> i & 1) != 0) x += l[i] / (3604 - l[i]); return x; }
    public int Adc(uint psel) {              // 1..8 = AIN0..7
      double x1 = X(L1, down & 31), x2 = X(L2, down >> 5 & 15), v = 0; bool on = Board.gpio.High(1, 10); double rail = 1 / (1 + .0178 * (x1 + x2));
      if (psel == 1) v = on ? 3604 * x1 / (1 + x1) * rail * (1 + .0178 * x1) : 0; else if (psel == 2) v = on ? 3604 * x2 / (1 + x2) * rail * (1 + .0178 * x2) : 0;
      else if (psel == 4) v = on ? 3740 * fader[0] * rail : 0; else if (psel == 7) v = on ? 3740 * fader[1] * rail : 0; else if (psel == 3) v = on ? 3740 * fader[2] * rail : 0; else if (psel == 8) v = on ? 3740 * fader[3] * rail : 0;
      else if (psel == 5) v = Battery / 2.005 / 3.6 * 4095;
      double u = rnd.NextDouble() + 1e-9, g = Math.Sqrt(-2 * Math.Log(u)) * Math.Cos(6.2832 * rnd.NextDouble());
      return (int)Math.Round(v * Unit + g * Noise);
    }
    public string Lights() {                 // 0..100 %: track 1-4, then the side from Function up to Play
      var t = new[] { (0, 29), (0, 26), (1, 15), (1, 14), (0, 1), (1, 12), (0, 0), (1, 13) };
      return string.Join(" ", t.Select(p => { foreach (var w in Board.pwm) { var d = w?.Duty(p.Item1, p.Item2) ?? -1; if (d >= 0) return (d * 100).ToString("F1"); } return Board.gpio.High(p.Item1, p.Item2) ? "100" : "0"; }));
    }
    // ---- which functions of the synth were called, and with what ----
    readonly List<string> calls = new List<string>(); public int CallsKept => calls.Count;
    public void Trace(string name, uint addr) { var cpu = (TranslationCPU)machine.SystemBus.GetCPUs().First(); var arm = (CortexM)cpu; cpu.AddHook(addr & ~1u, (c, pc) => { float s0 = BitConverter.ToSingle(BitConverter.GetBytes((uint)cpu.GetRegister(42).RawValue), 0); calls.Add($"{name} {(uint)arm.R[0].RawValue} {(uint)arm.R[1].RawValue} {s0:R}"); }); }
    public void SaveCalls(string path) { File.WriteAllLines(path, calls); calls.Clear(); }
    public void Dump(uint addr, int n, string path) { File.WriteAllBytes(path, machine.SystemBus.ReadBytes(addr, n)); }
    public string Faults() { lock(Board.faults) { var s = Board.faults.Count == 0 ? "none" : string.Join(" | ", Board.faults); return s; } }
    public void ClearFaults() { lock(Board.faults) Board.faults.Clear(); }
  }

  // ---------- pins ----------
  public class Gpio : Block {
    public Gpio(IMachine m) : base(m) { Board.gpio = this; }
    readonly uint[] o = new uint[2]; readonly uint[,] cnf = new uint[2, 32];
    public override void Reset() { }         // a soft reset resets the pins, but the levels then only matter for a moment
    public void PowerOn() { Array.Clear(o, 0, 2); for (int p = 0; p < 2; p++) for (int i = 0; i < 32; i++) cnf[p, i] = 2; Board.emmc?.Pins(); }
    public bool Level(int i) => (cnf[0, i] & 1) == 0 || (o[0] >> i & 1) != 0;   // a line of the memory chip: what the SP-1 puts on it, or up
    public bool High(int p, int i) => (cnf[p, i] & 1) != 0 && (o[p] >> i & 1) != 0;
    public uint Conf(int p, int i) => cnf[p, i];
    public new uint ReadDoubleWord(long a) => Read(a);
    uint In(int p) {
      uint v = 0;
      for (int i = 0; i < 32; i++) { uint c = cnf[p, i]; bool h = (c & 1) != 0 ? (o[p] >> i & 1) != 0 : (c >> 2 & 3) == 3;
        if (p == 0 && (c & 1) == 0) { if (i == 27 && Board.panel.Function) h = false; if (i == 22 && Board.panel.Usb && !Board.panel.Full && !High(0, 21)) h = false; if (i == 24 && Board.panel.Usb) h = false; }
        if (p == 0 && (c & 1) == 0 && (i == 7 && !Board.emmc.Dat || i == 8 && !Board.emmc.Cmd)) h = false;
        if ((c & 1) == 0 && (c & 2) != 0) h = false; if (h) v |= 1u << i; }
      return v;
    }
    protected override uint Read(long a) { int p = a >= 0x800 ? 1 : 0; long b = a - p * 0x300; if (b == 0x504) return o[p]; if (b == 0x510) return In(p); if (b >= 0x700 && b < 0x780) return cnf[p, (b - 0x700) / 4]; if (b == 0x514 || b == 0x518 || b == 0x51C) { uint d = 0; for (int i = 0; i < 32; i++) if ((cnf[p, i] & 1) != 0) d |= 1u << i; return d; } if (b == 0x508 || b == 0x50C) return o[p]; return 0; }
    protected override void Write(long a, uint v) {
      int p = a >= 0x800 ? 1 : 0; long b = a - p * 0x300;
      if (b == 0x504) o[p] = v; else if (b == 0x508) o[p] |= v; else if (b == 0x50C) o[p] &= ~v; else if (b == 0x518) { for (int i = 0; i < 32; i++) if ((v >> i & 1) != 0) cnf[p, i] |= 1; } else if (b == 0x51C) { for (int i = 0; i < 32; i++) if ((v >> i & 1) != 0) cnf[p, i] &= ~1u; }
      else if (b >= 0x700 && b < 0x780) cnf[p, (b - 0x700) / 4] = v;
      Board.emmc?.Pins(); if (p == 0 && (b == 0x508 || b == 0x50C) && (v & ~0x1C0u) == 0) return;   // only the lines of the memory chip
      Board.codecs?.Pins(); Board.radio?.Pins();
    }
  }

  // ---------- power and clock ----------
  public class PowerClock : Block {
    public PowerClock(IMachine m) : base(m) { Board.power = this; a = new After(m, this, "vbus"); b = new After(m, this, "clock"); }
    readonly After a, b; uint reas, gpreg, gpreg2; bool lf, hf, off, vbus, ready; uint next = 1u << 2; string log = "";
    public bool Off => off;
    public override void Reset() { base.Reset(); reas |= next; next = 1u << 2; lf = hf = false; off = false; if (vbus) a.Start(300, () => { if (EventsAfterReset) Event(7); a.Start(1500, () => { ready = true; if (EventsAfterReset) Event(9); }); }); }
    public bool EventsAfterReset { get; set; } = true;
    public void PowerOn() { reas = 0; next = 0; gpreg = gpreg2 = 0; }
    public void WillReset(uint why) { next = why; if (why == 2) gpreg2 = 0; }   // a watchdog reset clears GPREGRET2, measured by SP-Mix
    public void Vbus(bool on) { if (vbus == on) return; vbus = on; if (off) { if (on) Wake(1u << 20); return; } if (on) { Event(7); a.Start(2000, () => { ready = true; Event(9); }); } else { a.Stop(); ready = false; Event(8); } }
    public void Wake(uint why) { if (!off) return; next = why; log += $"{Now:F3}s wakes ({(why == 1u << 16 ? "Function" : "USB")}); "; ((IPeripheral)this).Log(LogLevel.Info, "wakes up"); machine.RequestReset(); }
    public string History() => log;
    protected override void Task(long o) { if (o == 0) { b.Start(360, () => { hf = true; Event(0); }); } else if (o == 4) hf = false; else if (o == 8) { lf = true; Event(1); } else if (o == 0xC) lf = false; }
    protected override uint Read(long o) {
      switch (o) { case 0x400: return reas; case 0x408: return hf ? 1u : 0; case 0x40C: return hf ? 0x10001u : 0x10000u; case 0x414: return lf ? 1u : 0; case 0x418: return lf ? 0x10002u : 0; case 0x41C: return 2; case 0x438: return (vbus ? 1u : 0) | (ready ? 2u : 0); case 0x51C: return gpreg; case 0x520: return gpreg2; }
      return base.Read(o);
    }
    protected override void Write(long o, uint v) {
      if (o == 0x400) reas &= ~v; else if (o == 0x51C) gpreg = v & 255; else if (o == 0x520) gpreg2 = v & 255;
      else if (o == 0x500 && v == 1) {
        off = true; log += $"{Now:F3}s sleeps; "; ((IPeripheral)this).Log(LogLevel.Info, "SYSTEM OFF");
        if (vbus) Board.Fault(machine, "sleep with USB power: only Function can wake it");
        if (reas != 0) Board.Fault(machine, $"sleep with RESETREAS {reas:X}");
        var g = Board.gpio; if ((g.Conf(0, 27) >> 16 & 3) != 3) Board.Fault(machine, "sleep without Function as the wake-up button"); if (g.High(0, 15) || g.High(0, 9) || g.High(0, 13) || g.High(0, 14) || g.High(1, 10)) Board.Fault(machine, "sleep, but a part of the board still has power"); if (g.High(0, 10) || Board.uart.On) Board.Fault(machine, "sleep, but the Bluetooth module or its serial line is still on");
        var l = Board.panel.Lights(); if (l.Split(' ').Any(x => x != "0" && x != "0.0")) Board.Fault(machine, "sleep with lights on: " + l);
        foreach (var c in machine.SystemBus.GetCPUs()) ((ICPU)c).IsHalted = true; Board.wdt.Stop();
      } else base.Write(o, v);
    }
  }

  // ---------- analog inputs ----------
  public class Saadc : Block {
    public Saadc(IMachine m) : base(m) { Board.adc = this; t = new After(m, this, "scan"); }
    readonly After t; bool started; public int Scans;
    public override void Reset() { base.Reset(); t.Stop(); started = false; }
    protected override void Task(long o) {
      if (o == 0) { if ((R(0x500) & 1) == 0) { Board.Fault(machine, "SAADC started while disabled"); return; } started = true; Event(0); }
      else if (o == 4 && started) { int n = 0; for (int c = 0; c < 8; c++) if (R(0x510 + c * 16) != 0) n++;
        t.Start(22 * n, () => { long p = R(0x62C); int k = 0, max = (int)R(0x630); for (int c = 0; c < 8 && k < max; c++) { uint s = R(0x510 + c * 16); if (s == 0) continue; if (R(0x518 + c * 16) != 0x00040000u) Board.Fault(machine, $"SAADC channel {c} set-up {R(0x518 + c * 16):X}"); machine.SystemBus.WriteWord((ulong)(p + 2 * k++), (ushort)(short)Board.panel.Adc(s)); } r[0x634] = (uint)k; Scans++; Event(2); Event(3); if (k == max) { started = false; Event(1); } }); }
      else if (o == 8) { t.Stop(); started = false; Event(5); }
    }
  }

  // ---------- the two sound chips on I2C ----------
  public class Codecs : Block {              // TWIM0
    public Codecs(IMachine m) : base(m) { Board.codecs = this; t = new After(m, this, "twim"); }
    readonly After t; readonly byte[] cs = new byte[65536], tas = new byte[65536]; int csPage, tasPage; bool csOn, tasOn; int reg; public bool CsDead { get; set; } public bool TasDead { get; set; } public int Writes;
    public override void Reset() { base.Reset(); t.Stop(); }
    public void Pins() { bool c = Board.gpio.High(0, 15), s = Board.gpio.High(0, 9); if (!c) { Array.Clear(cs, 0, cs.Length); csPage = 0; } if (!s) { Array.Clear(tas, 0, tas.Length); tasPage = 0; } bool was = Clock; csOn = c; tasOn = s; if (was != Clock || Board.i2s != null) Board.i2s?.ClockChanged(); }
    public bool Osc => Board.gpio.High(0, 13);
    public bool Clock => csOn && !CsDead && Osc && cs[0x1107] == 1 && cs[0x1207] == 0x34 && cs[0x1101] == 0x96;   // the CS42L42 makes the frame clock
    public string Phones() => !csOn ? "off" : cs[0x2001] == 1 ? $"on, mixer -{cs[0x2301]} dB" : "muted";
    public string Speaker() => !tasOn ? "off" : tas[0x130] != 0 && tas[0x12D] == 2 && tas[0x05] == 0x91 && tas[0x06] == 0x20 && tas[0x3F] == 0xB0 ? $"on, gain {tas[0x130] >> 4} x 6 dB" : "muted";
    bool Ack(uint a) => a == 0x48 ? csOn && !CsDead : a == 0x18 && tasOn && !TasDead;
    void Put(uint a, byte[] d) {
      Writes++; reg = d[0]; if (d.Length < 2) return;
      if (a == 0x48) { if (d[0] == 0) csPage = d[1]; else { cs[csPage << 8 | d[0]] = d[1]; Board.i2s?.ClockChanged(); } }
      else { if (d[0] == 0) tasPage = d[1]; else { tas[tasPage << 8 | d[0]] = d[1]; if (tasPage == 0 && d[0] == 1 && d[1] == 1) { Array.Clear(tas, 0, tas.Length); tasPage = 0; } } }
    }
    byte Get(uint a) { if (a == 0x18) return tas[tasPage << 8 | reg]; int x = csPage << 8 | reg; return x == 0x1001 ? (byte)0x42 : x == 0x1109 ? (byte)(cs[0x1107] == 1 && Osc ? 2 : 1) : x == 0x1B77 ? (byte)(Board.panel.Phones ? 0x80 : 0) : cs[x]; }
    void Fail() { r[0x4C4] = R(0x4C4) | 2; Event(9); }
    protected override void Task(long o) {
      uint a = R(0x588), sh = R(0x200);
      if (o == 8) { int n = (int)R(0x548); Event(20); t.Start(22.5 * (Ack(a) ? n + 1 : 1), () => { if (!Ack(a)) { Fail(); return; } var d = machine.SystemBus.ReadBytes(R(0x544), n); Put(a, d); r[0x54C] = (uint)n; Event(24); if ((sh & 1 << 7) != 0) Rx(a, sh); else if ((sh & 1 << 8) != 0) Event(18); else if ((sh & 1 << 9) != 0) t.Start(5, () => Event(1)); }); }
      else if (o == 0) Rx(a, sh); else if (o == 0x14) t.Start(5, () => Event(1));
    }
    void Rx(uint a, uint sh) { int n = (int)R(0x538); Event(19); t.Start(22.5 * (n + 1), () => { if (!Ack(a)) { Fail(); return; } var d = new byte[n]; for (int i = 0; i < n; i++) d[i] = Get(a); machine.SystemBus.WriteBytes(d, R(0x534)); r[0x53C] = (uint)n; Event(23); if ((sh & 1 << 12) != 0) t.Start(5, () => Event(1)); }); }
    protected override void Write(long o, uint v) { if (o == 0x4C4) r[o] = R(o) & ~v; else base.Write(o, v); }
  }

  // ---------- the sound output ----------
  public class I2s : Block {
    public I2s(IMachine m) : base(m) { Board.i2s = this; t = new After(m, this, "i2s"); }
    readonly After t; bool run, stopping; uint cur; int words; byte[] first; FileStream f; public int Blocks, Repeats, Loud; bool fresh; double t0 = -1;
    public void Record(string path) { f?.Dispose(); f = path == "" ? null : new FileStream(path, FileMode.Create); t0 = -1; }
    public string Status() => $"blocks {Blocks} repeated {Repeats} loud {Loud} clock {(Board.codecs.Clock ? "on" : "off")} running {run}";
    public double Started => t0;
    public override void Reset() { base.Reset(); t.Stop(); run = stopping = false; f?.Flush(); }
    void Latch() { cur = R(0x540); words = (int)R(0x550); if (!fresh && Blocks > 0) { Repeats++; if (first != null) for (int i = 0; i + 3 < first.Length; i += 4) if (Math.Abs(BitConverter.ToInt32(first, i)) > 2600) { Loud++; break; } } fresh = false; Event(5); Go(); }
    void Go() { if (!run || t.Busy || !Board.codecs.Clock) return; first = machine.SystemBus.ReadBytes(cur, words * 4); if (R(0x51C) != 2 || R(0x504) != 1 || R(0x528) != 0) Board.Fault(machine, $"I2S set-up: width {R(0x51C)} mode {R(0x504)} channels {R(0x528)}"); t.Start(words / 2 / 48000.0 * 1e6, Done); }
    void Done() {
      var now = machine.SystemBus.ReadBytes(cur, words * 4); if (!now.SequenceEqual(first)) Board.Fault(machine, "a sound block changed while it was playing");
      if (t0 < 0) t0 = Now; f?.Write(first, 0, first.Length); Blocks++;
      if (stopping) { run = stopping = false; Event(2); f?.Flush(); return; }
      Latch();
    }
    public void ClockChanged() { if (run && !t.Busy) Go(); }
    protected override void Task(long o) { if (o == 0) { if ((R(0x500) & 1) == 0) { Board.Fault(machine, "I2S started while disabled"); return; } run = true; stopping = false; fresh = true; Latch(); } else if (o == 4) { if (!run) { Event(2); return; } stopping = true; } }
    protected override void Write(long o, uint v) { if (o == 0x540) fresh = true; if (o == 0x500 && v == 0) { run = false; t.Stop(); } base.Write(o, v); }
  }

  // ---------- lights ----------
  public class Pwm : Block {
    public Pwm(IMachine m, int id) : base(m) { Board.pwm[id] = this; t = new After(m, this, "pwm"); for (int i = 0; i < 4; i++) r[0x560 + 4 * i] = 0xFFFFFFFF; }
    readonly After t; bool play; readonly uint[] cc = new uint[4]; int seq;
    public override void Reset() { base.Reset(); play = false; for (int i = 0; i < 4; i++) r[0x560 + 4 * i] = 0xFFFFFFFF; }
    public double Duty(int port, int pin) {
      if ((R(0x500) & 1) == 0) return -1;
      for (int c = 0; c < 4; c++) if (R(0x560 + 4 * c) == (uint)(port << 5 | pin)) { if (!play) return 0; uint top = R(0x508), v = machine.SystemBus.ReadWord(R(0x520 + 0x20 * seq) + (ulong)(2 * c)); double d = Math.Min(1.0, (v & 0x7FFF) / (double)top); return (v & 0x8000) != 0 ? d : 1 - d; }
      return -1;
    }
    protected override void Task(long o) { if (o == 8 || o == 0xC) { seq = o == 8 ? 0 : 1; play = true; Event(2 + seq); t.Start(500, () => { Event(4 + seq); }); } else if (o == 4) { t.Start(300, () => { play = false; Event(1); }); } }
  }

  // ---------- flash: a write clears bits, only a page wipe sets them, and the processor waits ----------
  public class Nvmc : Block {
    public Nvmc(IMachine m) : base(m) { Board.nvmc = this; for (int i = 0; i < mem.Length; i++) mem[i] = 0xFF; }
    public const uint Base = 0xC6000; public readonly byte[] mem = new byte[0x39000];   /* one page for the Bluetooth headphones, 48 pages for songs, and the eight of the versions before 0.11: six for long songs, and two for a log */ public int WordWrites, Wipes; public double Longest; readonly double[] part = new double[57]; public int CutAfter = -1; readonly Random rnd = new Random(3);
    public override void Reset() { base.Reset(); }
    void Stall(double us) { Longest = Math.Max(Longest, us); foreach (var c in machine.SystemBus.GetCPUs()) if (c is TranslationCPU t) t.SkipTime(TimeInterval.FromMicroseconds((ulong)us)); }
    public string Status() => $"words {WordWrites} wipes {Wipes} longest stop {Longest / 1000:F2} ms";
    public void Load(string p) { if (!File.Exists(p)) return; var b = File.ReadAllBytes(p); Array.Copy(b, 0, mem, mem.Length - b.Length, b.Length); }   /* a file from an older version has only the last pages */ public void Save(string p) { File.WriteAllBytes(p, mem.Skip(0x1000).ToArray()); } public void SaveAll(string p) { File.WriteAllBytes(p, mem); }   /* the songs; or also the page of the headphones */
    public void Program(long a, uint v, int n) {
      if (R(0x504) != 1) { Board.Fault(machine, $"flash write at {Base + a:X} without permission"); return; } if (n != 4) Board.Fault(machine, "flash write that is not a full word");
      for (int i = 0; i < 4; i++) mem[a + i] &= (byte)(v >> 8 * i); WordWrites++; Stall(41);
    }
    int Page(uint a) { if (a < Base || a > 0xFE000 || a % 0x1000 != 0) { Board.Fault(machine, $"page wipe at {a:X}, outside the songs"); return -1; } return (int)(a - Base) / 0x1000; }
    void Wipe(int p) { for (int i = 0; i < 0x1000; i++) mem[p * 0x1000 + i] = 0xFF; Wipes++; part[p] = 0; }
    protected override uint Read(long o) => o == 0x400 || o == 0x408 ? 1 : base.Read(o);
    protected override void Write(long o, uint v) {
      base.Write(o, v);
      if (o == 0x508) { if (R(0x504) != 2) { Board.Fault(machine, "page wipe without permission"); return; } int p = Page(v); if (p >= 0) { Wipe(p); Stall(85000); } }
      else if (o == 0x518) { if (R(0x504) != 2) { Board.Fault(machine, $"partial wipe without permission, CONFIG {R(0x504)}"); return; } int p = Page(v); if (p < 0) return; double ms = R(0x51C); part[p] += ms; Stall(ms * 1000 + 1080); for (int i = 0; i < 0x1000; i++) if (rnd.Next(20) == 0) mem[p * 0x1000 + i] = 0xFF; if (part[p] >= 85) Wipe(p); }
      else if (o == 0x50C || o == 0x514) Board.Fault(machine, "the firmware tried to wipe the whole chip");
    }
  }
  public class SongPages : IDoubleWordPeripheral, IWordPeripheral, IBytePeripheral, IKnownSize {
    public SongPages(IMachine m) { } public long Size => 0x39000; public void Reset() { }
    byte[] M => Board.nvmc.mem;
    public uint ReadDoubleWord(long o) => BitConverter.ToUInt32(M, (int)o); public ushort ReadWord(long o) => BitConverter.ToUInt16(M, (int)o); public byte ReadByte(long o) => M[o];
    public void WriteDoubleWord(long o, uint v) => Board.nvmc.Program(o, v, 4); public void WriteWord(long o, ushort v) => Board.nvmc.Program(o & ~3, v, 2); public void WriteByte(long o, byte v) => Board.nvmc.Program(o & ~3, v, 1);
  }

  // ---------- the clock of the operating system: 24 bits at 32768 Hz, so it starts again every 512 s ----------
  public class Rtc : Block {
    public Rtc(IMachine m) : base(m) { for (int i = 0; i < 5; i++) t[i] = new After(m, this, "rtc" + i); }
    readonly After[] t = new After[5]; readonly uint[] cc = new uint[4]; bool run; double t0; uint at0, evten; public int Overflows;
    public uint StartAt { get; set; }        // for tests: the first value of the counter
    public override void Reset() { base.Reset(); run = false; at0 = StartAt; evten = 0; for (int i = 0; i < 5; i++) t[i].Stop(); }
    double Ticks => run ? (Now - t0) * 32768.0 + 1e-6 : 0;
    uint Counter => (uint)((ulong)(at0 + Math.Floor(Ticks)) & 0xFFFFFF);
    void Arm(int i) {                        // i 0..3: compare, 4: overflow
      if (!run) { t[i].Stop(); return; }
      uint target = i == 4 ? 0 : cc[i], d = (target - Counter) & 0xFFFFFF; if (d == 0) d = 0x1000000; if (d == 1 && i < 4) d += 0x1000000;    // a compare value that is only one tick away does not count (specification)
      double us = (Math.Floor(Ticks) + d - Ticks) / 32768.0 * 1e6 + .05; t[i].Start(us, () => { if (i == 4) { Overflows++; Event(1); } else Event(16 + i); Arm(i); });
    }
    void All() { for (int i = 0; i < 5; i++) Arm(i); }
    protected override void Task(long o) { Board.Sync(); if (o == 0) { if (!run) { run = true; t0 = Now; All(); } } else if (o == 4) { at0 = Counter; run = false; All(); } else if (o == 8) { at0 = StartAt; t0 = Now; All(); } else if (o == 0xC) { at0 = 0xFFFFF0; t0 = Now; All(); } }
    protected override uint Read(long o) { if (o == 0x504) { Board.Sync(); return Counter; } if (o >= 0x540 && o < 0x550) return cc[(o - 0x540) / 4]; if (o == 0x340 || o == 0x344 || o == 0x348) return evten; return base.Read(o); }
    protected override void Write(long o, uint v) { if (o >= 0x540 && o < 0x550) { Board.Sync(); int i = (int)(o - 0x540) / 4; cc[i] = v & 0xFFFFFF; Arm(i); } else if (o == 0x344) evten |= v; else if (o == 0x348) evten &= ~v; else if (o == 0x340) evten = v; else base.Write(o, v); }
  }

  // ---------- the watchdog: started by the bootloader, 5 s ----------
  public class Wdt : Block {
    public Wdt(IMachine m) : base(m) { Board.wdt = this; t = new After(m, this, "wdt"); }
    readonly After t; bool run; uint asked; double fed; public double LongestWait; public int Barks;
    public override void Reset() { if (run && !barking) return; barking = false; run = false; t.Stop(); base.Reset(); }   // it runs on through a soft reset, with its settings
    bool barking; public void Stop() { run = false; t.Stop(); }
    void Arm() { asked = 0; fed = Now; t.Start((R(0x504) + 1) / 32768.0 * 1e6, Bark); }
    void Bark() { Event(0); Barks++; Board.Fault(machine, "the watchdog restarts the chip"); t.Start(61, () => { barking = true; Board.power.WillReset(2); machine.RequestReset(); }); }
    protected override void Task(long o) { if (o == 0 && !run) { run = true; Arm(); } }
    protected override uint Read(long o) => o == 0x400 ? run ? 1u : 0 : base.Read(o);
    protected override void Write(long o, uint v) {
      if (o >= 0x600 && o < 0x620) { if (v == 0x6E524635 && run) { asked |= 1u << (int)(o - 0x600) / 4; if ((asked & R(0x508)) == R(0x508)) { LongestWait = Math.Max(LongestWait, Now - fed); Arm(); } } return; }
      if (run && (o == 0x504 || o == 0x508 || o == 0x50C)) return; base.Write(o, v);
    }
  }
// ---------- the serial line to the Bluetooth module: DMA in both directions, 115200 baud, and a counter for what came ----------
  public class Ppi : Block { public Ppi(IMachine m) : base(m) { Board.ppi = this; } uint on;
    protected override uint Read(long o) => o == 0x500 || o == 0x504 || o == 0x508 ? on : base.Read(o);
    protected override void Write(long o, uint v) { if (o == 0x504) on |= v; else if (o == 0x508) on &= ~v; else if (o == 0x500) on = v; else base.Write(o, v); }
    public override void Reset() { base.Reset(); on = 0; }
    public void Fire(uint source) { for (int c = 0; c < 20; c++) if ((on >> c & 1) != 0 && R(0x510 + 8 * c) == source) { uint t = R(0x514 + 8 * c); if (t == 0x4001B008) Board.counter.Count(); else Board.Fault(machine, $"PPI to an unknown task {t:X}"); } }
  }
  public class Counter : Block {             // TIMER4 as a counter
    public Counter(IMachine m) : base(m) { Board.counter = this; } uint n; bool run; public bool Running => run;
    public void Count() { if (run && (R(0x504) == 1 || R(0x504) == 2) && R(0x508) == 3) n++; else Board.Fault(machine, "the counter does not count"); }
    protected override void Task(long o) { if (o == 0) run = true; else if (o == 4 || o == 0x10) run = false; else if (o == 0xC) n = 0; else if (o == 8) Count(); else if (o >= 0x40 && o < 0x58) r[0x540 + (o - 0x40)] = n; }
    public override void Reset() { base.Reset(); n = 0; run = false; }
  }
  public class Uarte : Block {
    public Uarte(IMachine m) : base(m) { Board.uart = this; t = new After(m, this, "uart"); }
    readonly After t; bool rx; uint ptr, max, n; public int Lost; public bool On => R(0x500) == 8;
    public override void Reset() { base.Reset(); t.Stop(); rx = false; }
    public bool Right => On && (R(0x524) == Board.radio.Speed || Board.radio.Rom) && R(0x50C) == (1u << 5 | 2) && R(0x514) == (1u << 5 | 4) && R(0x56C) == 0;
    protected override void Task(long o) {
      if (o == 0) { if (!On) { Board.Fault(machine, "the serial line started while it is off"); return; } rx = true; ptr = R(0x534); max = R(0x538); n = 0; Event(19); }
      else if (o == 4) { rx = false; Event(17); }
      else if (o == 8) { if (!On) { Board.Fault(machine, "the serial line sends while it is off"); return; } if (t.Busy) Board.Fault(machine, "a message starts before the last one is out"); var d = machine.SystemBus.ReadBytes(R(0x544), (int)R(0x548)); r[0x54C] = (uint)d.Length; Event(20);
        t.Start(d.Length * 86.8, () => { var now = machine.SystemBus.ReadBytes(R(0x544), d.Length); if (!now.SequenceEqual(d)) Board.Fault(machine, "a message changed on its way to the Bluetooth module"); Event(8); if (Right) Board.radio.Hear(d); }); }
      else if (o == 0xC) { t.Stop(); Event(22); }
    }
    public void Receive(byte b) {
      if (!rx || !Right) { Lost++; return; } machine.SystemBus.WriteBytes(new[] { b }, ptr + n); n++; Event(2); Board.ppi.Fire(0x40002108);
      if (n >= max) { r[0x53C] = n; Event(4); if ((R(0x200) >> 5 & 1) != 0) { ptr = R(0x534); max = R(0x538); n = 0; Event(19); } else rx = false; }
    }
  }
  // the module with its factory program, as SP-Mix has seen it on a real SP-1, and the headphones around it
  public class Radio : Block {
    public Radio(IMachine m) : base(m) { Board.radio = this; boot = new After(m, this, "radio boot"); send = new After(m, this, "radio line"); work = new After(m, this, "radio work"); find = new After(m, this, "radio search"); more = new After(m, this, "radio more"); }
    public override void Reset() { }         // it has its own reset pin
    class Dev { public string name; public byte[] who; public uint cls; public int db; public bool on, pairing; public byte[] key; }
    readonly List<Dev> air = new List<Dev>(); readonly After boot, send, work, find, more; readonly Queue<byte> line = new Queue<byte>(); readonly List<byte> got = new List<byte>(); readonly List<string> heard = new List<string>(); readonly Random rnd = new Random(5);
    bool alive, awake; byte[] key; Dev peer; string state = "off"; bool plays; int foundAt;
    public bool Dead { get; set; } public int DropFirst { get; set; } public bool Quiet { get; set; } public bool KeyLate { get; set; } public bool Mute { get; set; } public uint Speed { get; set; } = 0x01D60000; public bool RomOk { get; set; } public bool Rom; public int Wakes; public string Kept => key == null ? "none" : BitConverter.ToString(key).Replace("-", "");   // for tests: no answer at all; the first bytes get lost; it does not say that it started; the key comes after the connection; it does not say that the headphones play
    public string Status() => $"{state}{(plays ? " plays" : "")}{(peer != null ? " " + peer.name : "")}"; public string Heard() { var s = string.Join(" ", heard); heard.Clear(); return s; }
    static byte[] Bytes(string h) => Enumerable.Range(0, h.Length / 2).Select(i => Convert.ToByte(h.Substring(2 * i, 2), 16)).ToArray();
    public void Device(string name, string who, uint cls, int db, bool on, bool pairing) { var d = air.FirstOrDefault(x => x.name == name); if (d == null) { d = new Dev { name = name }; air.Add(d); } d.who = Bytes(who); d.cls = cls; d.db = db; d.on = on; d.pairing = pairing; if (!on && peer == d) Gone(); }
    public void Forget(string name) { air.First(x => x.name == name).key = null; }   // a person has deleted the SP-1 in the headphones
    public string KeyOf(string name) { var d = air.First(x => x.name == name); return d.key == null ? "none" : BitConverter.ToString(d.key).Replace("-", ""); }
    public void Calls(string name) { var d = air.First(x => x.name == name); if (alive && peer == null && d.on && Knows(d)) Join(d, false); }   // the headphones call the SP-1
    public void Stops() { if (peer != null && plays) { plays = false; Say(0x0508, new byte[] { 1, 0 }); } }
    public void Say(int what, byte[] d) { foreach (var b in new byte[] { 0x19, (byte)what, (byte)(what >> 8), (byte)d.Length, (byte)(d.Length >> 8) }.Concat(d)) line.Enqueue(b); Next(); }
    public void Noise(int n) { for (int i = 0; i < n; i++) line.Enqueue((byte)rnd.Next(256)); Next(); }
    void Next() { if (send.Busy || line.Count == 0 || !(alive || Rom) || Board.gpio.High(1, 1)) return; send.Start(86.8, () => { if (line.Count > 0 && (alive || Rom)) { var b = line.Dequeue(); if (DropFirst > 0) DropFirst--; else Board.uart.Receive(b); } Next(); }); }
    void Gone() { peer = null; plays = false; if (alive) { state = "ready"; Say(0x0505, new byte[] { 1, 0, 0x13 }); } }
    public void Pins() {
      bool up = Board.gpio.High(0, 10); if (up == awake) return; awake = up;
      if (!up) { foreach (var t in new[] { boot, send, work, find, more }) t.Stop(); alive = Rom = false; line.Clear(); got.Clear(); key = null; peer = null; plays = false; state = "off"; return; }   // without power it forgets the key
      Wakes++; state = "starts"; if (!Board.gpio.High(1, 1)) { if (!RomOk) Board.Fault(machine, "the Bluetooth module wakes up in its download mode"); state = "download"; Rom = true; return; } if (Dead) return;
      boot.Start(420000, () => { if (Board.gpio.High(1, 1)) Board.Fault(machine, "the Bluetooth module may not talk"); alive = true; state = "ready"; if (!Quiet) Say(0x0005, new byte[0]); });
    }
    bool Knows(Dev d) => d.key != null && key != null && key.Skip(2).Take(6).SequenceEqual(d.who) && key.Skip(8).SequenceEqual(d.key);
    void Key(Dev d) => Say(0x0004, new byte[] { 0x10, 0x02 }.Concat(d.who).Concat(d.key).ToArray());
    void Join(Dev d, bool pair) {
      if (pair) { d.key = new byte[132]; rnd.NextBytes(d.key); key = new byte[] { 0x10, 0x02 }.Concat(d.who).Concat(d.key).ToArray(); d.pairing = false; Say(0x0008, new byte[] { 0 }); if (!KeyLate) Key(d); }
      peer = d; state = "connected"; Say(0x0011, new byte[] { 1, 0 }); Say(0x0502, d.who.Concat(new byte[] { 1, 0, 0 }).ToArray()); if (pair && KeyLate) more.Start(300000, () => Key(d));
    }
    public void Hear(byte[] d) { bool hello = d.SequenceEqual(new byte[] { 1, 3, 0x0C, 0 }); if (Rom) { if (hello) { foreach (var b in new byte[] { 4, 0x0E, 4, 1, 3, 0x0C, 0 }) line.Enqueue(b); Next(); } else Board.Fault(machine, "an order for the ROM of the Bluetooth module"); return; } if (!alive || hello && RomOk) return; got.AddRange(d); while (got.Count >= 5) { if (got[0] != 0x19) { Board.Fault(machine, $"a message for the Bluetooth module starts with {got[0]:X2}"); got.Clear(); return; } int n = got[3] | got[4] << 8; if (got.Count < 5 + n) return; var p = got.Skip(5).Take(n).ToArray(); int what = got[1] | got[2] << 8; got.RemoveRange(0, 5 + n); Do(what, p); } }
    void Do(int what, byte[] p) {
      heard.Add($"{what:x4}{(what == 5 ? $"({p.Length})" : what == 7 || what == 0x501 ? "(" + BitConverter.ToString(p).Replace("-", "") + ")" : "")}");
      if (what == 0x0005) { key = p; Say(0x0001, new byte[] { 0 }); }
      else if (what == 0x0007) { Say(0x0001, new byte[] { 0 }); find.Stop(); if (p[0] != 0) { foundAt = 0; Find(); } }
      else if (what == 0x0501) {
        if (p.Length != 7 || p[6] != 0) Board.Fault(machine, "the sound does not come over the I2S lines"); Say(0x0501, new byte[] { 0 }); var to = air.FirstOrDefault(x => x.who.SequenceEqual(p.Take(6))); state = "calls";
        bool old = to != null && key != null && key.Skip(2).Take(6).SequenceEqual(to.who) && !Knows(to);   // the headphones have forgotten the key that the module still has: this fails
        if (to != null && to.on && !old && (to.pairing || Knows(to))) work.Start(900000, () => { if (to.on) Join(to, to.pairing); else Say(0x0504, to.who); }); else work.Start(5120000, () => { state = "ready"; Say(0x0504, p.Take(6).Concat(new byte[] { 4 }).ToArray()); });
      }
      else if (what == 0x0503) { if (peer == null || p.Length != 4 || (p[0] | p[1] << 8) != 1 || p[2] != 3 || p[3] != 1) Board.Fault(machine, "the order to play is wrong"); else { Say(0x0501, new byte[] { 0 }); more.Start(60000, () => { if (!Board.codecs.Clock) Board.Fault(machine, "no sound clock for the headphones"); plays = true; if (!Mute) Say(0x0507, new byte[] { 1, 0 }); }); } }
      else if (what == 0x0502) { Say(0x0501, new byte[] { 0 }); if (peer != null) more.Start(80000, Gone); }
      else if (what == 0xFF02) Say(0xFF02, new byte[] { 6, 4, 0, 61, 0, 6, 7, 0, 0, 5, 7, 0x11, 0xFF });
      else if (what == 0x0008 || what == 0x000B) Say(0x0001, new byte[] { 0 });
      else Board.Fault(machine, $"an order that this firmware must not give to the Bluetooth module: {what:X4}");
    }
    void Find() {                            // one search has 10.24 s
      find.Start(foundAt == 0 ? 700000 : 1300000, () => { var l = air.Where(x => x.on && x.pairing).ToList(); if (foundAt < 7) { foreach (var x in l) if ((foundAt + l.IndexOf(x)) % 2 == 0 || l.Count == 1) { var name = Encoding.ASCII.GetBytes(x.name); Say(0x0006, x.who.Concat(new byte[] { (byte)x.cls, (byte)(x.cls >> 8), (byte)(x.cls >> 16), (byte)(sbyte)(x.db + rnd.Next(-3, 4)), (byte)(name.Length + 1), 9 }).Concat(name).Concat(new byte[180]).ToArray()); } foundAt++; Find(); } else { Say(0x0007, new byte[0]); } });
    }
  }
  public class Quiet : Block { public Quiet(IMachine m, long size = 0x1000) : base(m) { s = size; } readonly long s; public override long Size => s; }   // accepts all, does nothing
}
