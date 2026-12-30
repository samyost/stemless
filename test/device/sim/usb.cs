// USB device hardware of the nRF52840 and a computer at the other end of the cable. Part of the simulated SP-1, see sp1.cs.
using System; using System.Collections.Generic; using System.Linq; using System.Text;
using Antmicro.Renode.Core; using Antmicro.Renode.Logging; using Antmicro.Renode.Peripherals;

namespace Antmicro.Renode.Peripherals.SP1
{
  public class Usbd : Block {
    public Usbd(IMachine m) : base(m) { Board.usb = this; dma = new After(m, this, "usb-dma"); host = new After(m, this, "computer"); Reading = true; }
    readonly After dma, host;
    readonly byte[][] inBuf = new byte[8][], outBuf = new byte[8][]; readonly bool[] inFull = new bool[8], outReady = new bool[8], haltIn = new bool[8], haltOut = new bool[8];
    bool rcv, status, stall0; uint eps;
    // ---- the device side ----
    public override void Reset() { base.Reset(); Clear(); dma.Stop(); bool was = co != null; co = null; host.Stop(); configured = false; if (was) log.Append($"{Now:F3} the SP-1 went away; "); }
    void Clear() { for (int i = 0; i < 8; i++) { inFull[i] = outReady[i] = haltIn[i] = haltOut[i] = false; inBuf[i] = outBuf[i] = null; } rcv = status = stall0 = false; eps = 0; }
    public void Unplugged() { co = null; host.Stop(); configured = open = false; }
    protected override uint Read(long o) {
      if (o == 0x46C) return eps; if (o >= 0x420 && o < 0x440) return haltIn[(o - 0x420) / 4] ? 1u : 0; if (o >= 0x444 && o < 0x464) return haltOut[(o - 0x444) / 4] ? 1u : 0; return base.Read(o);
    }
    protected override void Write(long o, uint v) {
      if (o == 0x46C) { eps &= ~v; return; } if (o == 0x400) { r[o] = R(o) & ~v; return; }
      if (o >= 0x4A4 && o < 0x4C0) { int n = (int)(o - 0x4A0) / 4; outReady[n] = true; r[o] = 0; return; }
      if (o == 0x518) { int n = (int)(v & 7); bool st = (v >> 8 & 1) != 0; if ((v & 0x80) != 0) haltIn[n] = st; else haltOut[n] = st; return; }
      if (o == 0x500 && v == 1) { r[0x400] = R(0x400) | 1u << 11; ev[22] = 1; } if (o == 0x500 && v == 0) { Clear(); r[0x504] = 0; co = null; host.Stop(); configured = false; }
      if (o == 0x504 && v == 1 && R(o) == 0) { base.Write(o, v); if (!Board.panel.Usb) Board.Fault(machine, "USB pull-up without a cable"); Run(Computer()); return; }
      if (o == 0x504 && v == 0) { co = null; host.Stop(); configured = false; }
      base.Write(o, v);
    }
    protected override void Task(long o) {
      if (o >= 4 && o < 0x24 || o >= 0x28 && o < 0x48) {
        bool isIn = o < 0x24; int n = (int)(o - (isIn ? 4 : 0x28)) / 4; long b = (isIn ? 0x600 : 0x700) + 0x14 * n; uint p = R(b), len = R(b + 4);
        if (dma.Busy) Board.Fault(machine, "two USB transfers at the same time"); if (R(0x52C) != 0) Board.Fault(machine, "USB transfer in low power"); if (len > 64) Board.Fault(machine, $"USB transfer of {len} bytes"); if (len > 0 && (p < 0x20000000 || p + len > 0x20040000)) Board.Fault(machine, $"USB transfer outside the RAM: {p:X}");
        ev[1] = 1;
        dma.Start(3 + .06 * len, () => {
          r[b + 8] = len;
          if (isIn) { if (inFull[n]) Board.Fault(machine, $"USB endpoint {n} written twice"); inBuf[n] = machine.SystemBus.ReadBytes(p, (int)len); inFull[n] = true; Event(2 + n); }
          else { var d = outBuf[n] ?? new byte[0]; if (len > d.Length) len = (uint)d.Length; machine.SystemBus.WriteBytes(d.Take((int)len).ToArray(), p); r[b + 8] = len; outBuf[n] = null; if (n > 0) outReady[n] = true; Event(12 + n); }
        });
      } else if (o == 0x4C) rcv = true; else if (o == 0x50) status = true; else if (o == 0x54) stall0 = true;
    }
    // ---- the computer ----
    IEnumerator<double> co; bool configured, open; int epIn, epOut, iface, epMidi; byte[] got; string bad; readonly StringBuilder log = new StringBuilder(); readonly Queue<IEnumerable<double>> todo = new Queue<IEnumerable<double>>(); readonly List<byte> rx = new List<byte>(); readonly Queue<byte> tx = new Queue<byte>(), midi = new Queue<byte>();
    public double PacketUs { get; set; } = 125;   // the computer looks again after so long. A fast one sends 19 packets of 64 bytes in a millisecond: 52
    public bool Reading { get; set; } public string Descriptor { get; private set; } public string Names { get; private set; } public long Packets;
    public bool Configured => configured; public bool Open => open;
    void Run(IEnumerable<double> c) { co = c.GetEnumerator(); host.Start(1, Step); }
    void Step() { var c = co; if (c == null) return; if (c.MoveNext()) { if (co == c) host.Start(c.Current, Step); } else if (co == c) co = null; }
    IEnumerable<double> Control(int rt, int rq, int val, int idx, int len, byte[] send = null) {
      bad = null; got = null; rcv = status = stall0 = false; inFull[0] = false; outBuf[0] = null; r[0x4A0] = 0;
      r[0x480] = (uint)rt; r[0x484] = (uint)rq; r[0x488] = (uint)val & 255; r[0x48C] = (uint)val >> 8; r[0x490] = (uint)idx & 255; r[0x494] = (uint)idx >> 8; r[0x498] = (uint)len & 255; r[0x49C] = (uint)len >> 8;
      Event(23); yield return 60;
      if (rt == 0 && rq == 5) { r[0x470] = (uint)val & 127; yield return 2000; yield break; }     // the chip answers SET_ADDRESS by itself
      var l = new List<byte>(); int wait = 0;
      if (len > 0 && (rt & 0x80) != 0) {
        for (;;) { while (!inFull[0] && !stall0) { if (++wait > 5000) { bad = "no answer"; yield break; } yield return 50; } if (stall0) { bad = "stall"; yield break; }
          var d = inBuf[0]; inFull[0] = false; l.AddRange(d); Event(10); yield return 60; if (d.Length < 64 || l.Count >= len) break; }
        got = l.ToArray();
      } else for (int i = 0; i < len; i += 64) { while (!rcv && !stall0) { if (++wait > 5000) { bad = "no answer"; yield break; } yield return 50; } if (stall0) { bad = "stall"; yield break; }
          rcv = false; outBuf[0] = send.Skip(i).Take(64).ToArray(); r[0x4A0] = (uint)outBuf[0].Length; Event(10); yield return 60; }
      while (!status && !stall0) { if (++wait > 5000) { bad = "no status"; yield break; } yield return 50; } if (stall0) bad = "stall";
      yield return 100;
    }
    void BusReset() { r[0x470] = 0; Clear(); Event(0); }
    void Say(string s) { log.Append($"{Now:F3} {s}; "); }
    string Str(byte[] d) => d == null || d.Length < 2 ? "?" : Encoding.Unicode.GetString(d, 2, d.Length - 2);
    IEnumerable<double> Computer() {
      Say("the computer sees a device"); yield return 100000; BusReset(); yield return 12000;
      foreach (var w in Control(0x80, 6, 0x100, 0, 64)) yield return w; if (bad != null) { Say("device descriptor: " + bad); yield break; }
      BusReset(); yield return 12000;
      foreach (var w in Control(0, 5, 11, 0, 0)) yield return w;
      foreach (var w in Control(0x80, 6, 0x100, 0, 18)) yield return w; if (bad != null) { Say("device descriptor 2: " + bad); yield break; } var dev = got;
      foreach (var w in Control(0x80, 6, 0x200, 0, 9)) yield return w; if (bad != null) { Say("short set-up descriptor: " + bad); yield break; } int total = got[2] | got[3] << 8;
      foreach (var w in Control(0x80, 6, 0x200, 0, total)) yield return w; if (bad != null || got.Length != total) { Say("set-up descriptor: " + bad); yield break; } var cfg = got;
      Descriptor = BitConverter.ToString(dev).Replace("-", "") + " " + BitConverter.ToString(cfg).Replace("-", "");
      foreach (var w in Control(0x80, 6, 0x300, 0, 255)) yield return w; int lang = got == null ? 0x409 : got[2] | got[3] << 8; var names = new List<string>();
      foreach (int i in new[] { dev[14], dev[15], dev[16] }) { foreach (var w in Control(0x80, 6, 0x300 | i, lang, 255)) yield return w; names.Add(Str(got)); } Names = string.Join(" / ", names);
      foreach (var w in Control(0x80, 6, 0x600, 0, 10)) yield return w; if (bad != "stall") Say("device qualifier: " + (bad ?? "answered"));   // a full-speed device must stall this one
      int cls = 0; epMidi = 0; for (int i = 0; i < cfg.Length; i += cfg[i]) { if (cfg[i] == 0) break; if (cfg[i + 1] == 4) { cls = cfg[i + 5]; if (cls == 2) iface = cfg[i + 2]; if (cls == 1 && cfg[i + 6] == 3) cls = 0x103; } if (cfg[i + 1] == 5 && cls == 0x103 && (cfg[i + 2] & 0x80) == 0) epMidi = cfg[i + 2]; if (cfg[i + 1] == 5 && cls == 10) { if ((cfg[i + 2] & 0x80) != 0) epIn = cfg[i + 2] & 15; else epOut = cfg[i + 2]; } }
      foreach (var w in Control(0, 9, cfg[5], 0, 0)) yield return w; if (bad != null) { Say("set configuration: " + bad); yield break; }
      configured = true; Say($"ready, data endpoints {epIn} in, {epOut} out");
      while (true) {
        if (todo.Count > 0) { foreach (var w in todo.Dequeue()) yield return w; continue; }
        if (open && Reading && (R(0x510) >> epIn & 1) != 0 && inFull[epIn] && !haltIn[epIn]) { rx.AddRange(inBuf[epIn]); inFull[epIn] = false; Packets++; eps |= 1u << epIn; Event(24); }
        if (tx.Count > 0 && (R(0x514) >> epOut & 1) != 0 && outReady[epOut] && !haltOut[epOut]) { var d = new List<byte>(); while (d.Count < 64 && tx.Count > 0) d.Add(tx.Dequeue()); outBuf[epOut] = d.ToArray(); outReady[epOut] = false; r[0x4A0 + 4 * epOut] = (uint)d.Count; eps |= 1u << 16 + epOut; Event(24); }
        if (epMidi > 0 && midi.Count > 0 && (R(0x514) >> epMidi & 1) != 0 && outReady[epMidi] && !haltOut[epMidi]) { var d = new List<byte>(); while (d.Count < 64 && midi.Count > 0) d.Add(midi.Dequeue()); outBuf[epMidi] = d.ToArray(); outReady[epMidi] = false; r[0x4A0 + 4 * epMidi] = (uint)d.Count; eps |= 1u << 16 + epMidi; Event(24); }
        yield return PacketUs;
      }
    }
    public void OpenPort() { todo.Enqueue(Port(3)); } public void ClosePort() { todo.Enqueue(Port(0)); }
    IEnumerable<double> Port(int lines) { if (lines != 0) { foreach (var w in Control(0x21, 0x20, 0, iface, 7, new byte[] { 0, 0xC2, 1, 0, 0, 0, 8 })) yield return w; if (bad != null) Say("line coding: " + bad); open = true; } foreach (var w in Control(0x21, 0x22, lines, iface, 0)) yield return w; if (bad != null) Say("line state: " + bad); if (lines == 0) open = false; }
    public void Send(string hex) { for (int i = 0; i + 1 < hex.Length; i += 2) tx.Enqueue(Convert.ToByte(hex.Substring(i, 2), 16)); }
    public void SendMidi(string hex) { for (int i = 0; i + 1 < hex.Length; i += 2) midi.Enqueue(Convert.ToByte(hex.Substring(i, 2), 16)); } public int MidiLeft => midi.Count; public int MidiPlace => epMidi;   // four bytes for each message
    public void SendFile(string path) { foreach (var b in System.IO.File.ReadAllBytes(path)) tx.Enqueue(b); } public int Left => tx.Count;
    public string Take() { var s = BitConverter.ToString(rx.ToArray()).Replace("-", ""); rx.Clear(); return s; }
    public string History() { return log.ToString(); }
    public void Suspend() { r[0x400] = R(0x400) | 1u << 8; Event(22); } public void ResumeBus() { r[0x52C] = 0; r[0x400] = R(0x400) | 1u << 9; Event(22); }
    public void BusResetNow() { BusReset(); configured = open = false; Run(Computer()); }
  }

  // ---------- facts about the chip that the start-up code reads ----------
  public class Info : IDoubleWordPeripheral, IKnownSize {   // FICR 0x10000000 and UICR 0x10001000
    public Info(IMachine m) { machine = m; Revision = 3; NfcPins = 0xFFFFFFFE; } public uint NfcPins { get; set; } readonly IMachine machine; public uint Revision { get; set; } public long Size => 0x2000; public void Reset() { }
    public uint ReadDoubleWord(long o) { switch (o) { case 0x10: return 4096; case 0x14: return 256; case 0x60: return 0x11223344; case 0x64: return 0x55667788; case 0x100: return 0x52840; case 0x104: return 0x41414630; case 0x10C: return 256; case 0x110: return 1024; case 0x130: return 8; case 0x134: return Revision; case 0x120C: return NfcPins; } return 0xFFFFFFFF; }
    public void WriteDoubleWord(long o, uint v) { if (o == 0x120C && NfcPins == 0xFFFFFFFF && v == 0xFFFFFFFE) { NfcPins = v; Logger.Log(LogLevel.Info, "NFC pins set as normal pins"); return; } Board.Fault(machine, $"write of {v:X} to {0x10000000 + o:X}, the chip's own settings"); }
  }
  public class LastPage : IDoubleWordPeripheral, IKnownSize { public LastPage(IMachine m) { machine = m; } readonly IMachine machine; public long Size => 0x1000; public void Reset() { } public uint ReadDoubleWord(long o) => 0xFFFFFFFF; public void WriteDoubleWord(long o, uint v) { Board.Fault(machine, "write to the last page, which belongs to the bootloader"); } }
}
