// The large memory chip of the simulated SP-1, and SPIM3, which moves its data. Written from the eMMC standard (JEDEC JESD84-B50) and the notes in firmware/src/emmc.c.
using System; using System.Collections.Generic; using System.IO; using System.Linq;
using Antmicro.Renode.Core; using Antmicro.Renode.Logging; using Antmicro.Renode.Peripherals; using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.SP1
{
  public class Emmc : Block {                // the chip sees the levels of the pins: the clock P0.06, the data P0.07, the orders P0.08, its power P0.14, its reset P1.08
    public Emmc(IMachine m) : base(m) { Board.emmc = this; t = new After(m, this, "spim3"); }
    readonly After t; bool spimOwns;
    public const uint Blocks = 7471104; public uint Part { get; set; } = 2048 + 20 * 65536;   /* its size, and the last part, which is the only one that the firmware may change */
    readonly Dictionary<uint, byte[]> mem = new Dictionary<uint, byte[]>();
    enum St { Idle, Ready, Ident, Stby, Tran, Data, Rcv, Prg } St st;
    bool power, clk, cmdLine = true, datLine = true; double onAt;
    // tests
    public bool Dead { get; set; } public double ReadyMs { get; set; } = 25; public double BusyUs { get; set; } = 120; public double ReadUs { get; set; } public int WrongReads { get; set; } public int GoodFirst { get; set; } public int NoWrites { get; set; } public int DeafOrders { get; set; }
    public int Orders, Reads, Writes, Starts; readonly Dictionary<int, int> which = new Dictionary<int, int>();
    public string Status() => $"{(power ? "on" : "off")} {st}, starts {Starts}, orders {Orders}, reads {Reads}, writes {Writes}, kinds {string.Join(" ", which.OrderBy(k => k.Key).Select(k => k.Key + ":" + k.Value))}";
    public void ClearCounts() { Orders = Reads = Writes = Starts = 0; which.Clear(); }
    public void Fill(uint block, uint count, int seed) { var r = new Random(seed); for (uint i = 0; i < count; i++) { var b = new byte[512]; r.NextBytes(b); mem[block + i] = b; } }
    public string Hex(uint block, int n) => BitConverter.ToString(Get(block), 0, n).Replace("-", "").ToLower();
    public void Save(string path) { using (var w = new BinaryWriter(File.Create(path))) foreach (var k in mem.OrderBy(k => k.Key)) { w.Write(k.Key); w.Write(k.Value); } }
    public void Load(string path) { mem.Clear(); using (var f = new BinaryReader(File.OpenRead(path))) while (f.BaseStream.Position < f.BaseStream.Length) { var k = f.ReadUInt32(); mem[k] = f.ReadBytes(512); } }
    public void DumpBlocks(uint block, uint count, string path) { using (var f = File.Create(path)) for (uint i = 0; i < count; i++) f.Write(Get(block + i), 0, 512); }
    byte[] Get(uint b) => mem.TryGetValue(b, out var v) ? v : new byte[512];
    public override void Reset() { base.Reset(); t.Stop(); spimOwns = false; }   // the chip itself goes on
    public bool Cmd => !power || cmdLine; public bool Dat => !power || datLine;   // what the chip puts on its two lines
    bool drivesDat;

    // ---- pins ----
    public void Pins() {
      bool p = Board.gpio.High(0, 14);
      if (p != power) { power = p; onAt = Now; st = St.Idle; cmdLine = datLine = true; drivesDat = false; inBits = 0; reply = null; outData = null; wants = false; busyTill = 0; multi = false; if (p) Starts++; }
      if (spimOwns) return; bool c = Board.gpio.High(0, 6); if (c == clk) return; clk = c;
      if (!power) { if (c) Board.Fault(machine, "the memory chip gets a clock without power"); return; }
      if (c) Up(Board.gpio.Level(8), Board.gpio.Level(7)); else Down();
    }
    // ---- orders: 48 bits, taken while the clock goes up ----
    int inBits; ulong inWord; byte[] reply; int replyAt, wait, replyBits;
    void Up(bool cmd, bool dat) {
      if (reply == null) { if (inBits == 0) { if (!cmd) { inWord = 0; inBits = 1; } } else { inWord = inWord << 1 | (cmd ? 1u : 0u); if (++inBits == 48) { inBits = 0; Order(inWord); } } }
      if (wants) Take(dat);
    }
    void Down() {
      if (reply != null) { if (wait > 0) wait--; else if (replyAt < replyBits) { cmdLine = (reply[replyAt / 8] >> (7 - replyAt % 8) & 1) != 0; replyAt++; } else { cmdLine = true; reply = null; } }
      NextOut();
    }
    static byte Crc7(byte[] d, int n) { int c = 0; for (int i = 0; i < n; i++) for (int b = 7; b >= 0; b--) { int x = (d[i] >> b & 1) ^ (c >> 6 & 1); c = (c << 1 & 0x7F) ^ (x != 0 ? 9 : 0); } return (byte)(c << 1 | 1); }
    static int Crc16(byte[] d) { int c = 0; foreach (var b in d) { c ^= b << 8; for (int i = 0; i < 8; i++) c = (c & 0x8000) != 0 ? (c << 1 ^ 0x1021) & 0xFFFF : c << 1 & 0xFFFF; } return c; }
    void Say(byte[] r, int bits) { reply = r; replyAt = 0; replyBits = bits; wait = 6; }
    void R1(int k) { uint s = (uint)st << 9 | (Now >= busyTill ? 1u << 8 : 0); var r = new byte[] { (byte)k, (byte)(s >> 24), (byte)(s >> 16), (byte)(s >> 8), (byte)s, 0 }; r[5] = Crc7(r, 5); Say(r, 48); }
    void Order(ulong w) {
      var f = new[] { (byte)(w >> 40), (byte)(w >> 32), (byte)(w >> 24), (byte)(w >> 16), (byte)(w >> 8), (byte)w }; int k = f[0] & 63; uint a = (uint)(f[1] << 24 | f[2] << 16 | f[3] << 8 | f[4]);
      if (Dead) return; if (f[0] >> 6 != 1 || f[5] != Crc7(f, 5)) { Board.Fault(machine, $"a broken order for the memory chip: {BitConverter.ToString(f)}"); return; } Orders++; which[k] = which.TryGetValue(k, out var n) ? n + 1 : 1;
      if (DeafOrders > 0) { DeafOrders--; return; }
      if (k == 0) { st = St.Idle; return; }
      if (k == 1 && st == St.Idle) { bool up = Now - onAt > ReadyMs / 1000; Say(new byte[] { 0x3F, (byte)(up ? 0xC0 : 0), 0xFF, 0x80, 0x80, 0xFF }, 48); if (up) st = St.Ready; return; }
      if (k == 2 && st == St.Ready) { var c = new byte[17]; c[0] = 0x3F; new byte[] { 0x11, 1, 0, 0x30, 0x30, 0x34, 0x47, 0x33, 0x30, 0, 1, 2, 3, 4, 5 }.CopyTo(c, 1); c[16] = Crc7(c.Skip(1).ToArray(), 15); Say(c, 136); st = St.Ident; return; }
      if (k == 3 && st == St.Ident) { rca = a; R1(k); st = St.Stby; return; }
      if (k == 7 && st == St.Stby && a == rca) { R1(k); st = St.Tran; return; }
      if (k == 13) { R1(k); return; }
      if (k == 16 && st == St.Tran && a == 512) { R1(k); return; }
      if (k == 8 && st == St.Tran) { var x = new byte[512]; BitConverter.GetBytes(Blocks).CopyTo(x, 212); x[192] = 7; R1(k); Give(x); return; }
      if (k == 17 && st == St.Tran && Now >= busyTill) { R1(k); if (a >= Blocks) { Board.Fault(machine, $"a read outside of the memory chip: {a}"); return; } Reads++; Give(Get(a)); return; }
      if ((k == 24 || k == 25) && st == St.Tran && Now >= busyTill) {
        R1(k); if (a >= Blocks || a < Blocks - Part) { Board.Fault(machine, $"a write outside of our part of the memory chip: {a}"); return; } at = a; multi = k == 25; st = St.Rcv; wants = true; got = -1; return; }
      if (k == 12 && (st == St.Rcv || st == St.Prg)) { if (got > 0) Board.Fault(machine, "a row of blocks ends in the middle of a block"); R1(k); wants = false; multi = false; st = St.Tran; if (Now >= busyTill) busyTill = Now + BusyUs * 1e-6; busyAfter = true; return; }
      if (k == 12) { R1(k); return; }
      Board.Fault(machine, $"order {k} in the state {st}{(Now < busyTill ? ", while the chip is busy" : "")}");
    }
    uint rca, at; bool multi, busyAfter; double busyTill;

    // ---- data to the SP-1: a start bit, 4096 bits, the check number, an end bit ----
    byte[] outData; int outAt; int outWait; double dataAt;
    void Give(byte[] d) { var x = new byte[514]; d.CopyTo(x, 0); int c = Crc16(d); if (GoodFirst > 0) GoodFirst--; else if (WrongReads > 0) { WrongReads--; c ^= 1; }   /* GoodFirst: so many blocks arrive well before the wrong ones */ x[512] = (byte)(c >> 8); x[513] = (byte)c; outData = x; outAt = -1; outWait = 6 + 48 - 6; dataAt = Now + ReadUs * 1e-6; st = St.Data; drivesDat = true; datLine = true; }   /* it starts right after the answer */
    void NextOut() {
      if (outData != null) { if (outWait > 0) { outWait--; return; } if (outAt == -1 && Now < dataAt) return; if (outAt == -1) { datLine = false; outAt = 0; return; } if (outAt < 514 * 8) { datLine = (outData[outAt / 8] >> (7 - outAt % 8) & 1) != 0; outAt++; return; } datLine = true; outData = null; drivesDat = false; st = St.Tran; return; }
      if (token != null) { if (tokenWait > 0) { tokenWait--; return; } if (tokenAt < 5) { drivesDat = true; datLine = token[tokenAt++] != 0; return; } token = null; busyTill = Now + BusyUs * 1e-6; datLine = false; return; }
      if (Now < busyTill) { drivesDat = true; datLine = busyAfter && reply != null ? datLine : false; return; }
      if (!wants || got < 0) { datLine = true; if (outData == null) drivesDat = false; if (st == St.Prg) { st = multi ? St.Rcv : St.Tran; wants = multi; got = -1; } busyAfter = false; }
    }
    // ---- data from the SP-1 ----
    bool wants; int got = -1; readonly byte[] inData = new byte[514]; int[] token; int tokenAt, tokenWait;
    void Take(bool dat) {
      if (got < 0) { if (!dat) { got = 0; Array.Clear(inData, 0, 514); } return; }
      if (got < 514 * 8) { if (dat) inData[got / 8] |= (byte)(0x80 >> got % 8); got++; return; }
      if (!dat) Board.Fault(machine, "a block for the memory chip without its end bit"); got = -1; wants = false; st = St.Prg;
      bool good = Crc16(inData.Take(512).ToArray()) == (inData[512] << 8 | inData[513]); if (NoWrites > 0) { NoWrites--; good = false; }
      if (good) { mem[at] = inData.Take(512).ToArray(); Writes++; at++; } token = good ? new[] { 0, 0, 1, 0, 1 } : new[] { 0, 1, 0, 1, 1 }; tokenAt = 0; tokenWait = 1;
    }

    // ---- SPIM3 in mode 0: it reads while the clock goes up, and the next bit comes when it goes down ----
    protected override void Task(long o) {
      if (o == 0x10) {
        if (R(0x500) != 7) { Board.Fault(machine, "SPIM3 started while it is off"); return; } bool send = R(0x50C) != 0xFFFFFFFF, take = R(0x510) != 0xFFFFFFFF; int n = (int)(send ? R(0x548) : R(0x538)); long p = send ? R(0x544) : R(0x534);
        if (R(0x508) != 6 || send == take || (send ? R(0x50C) : R(0x510)) != 7 || R(0x554) != 0 || R(0x524) != 0x0A000000) Board.Fault(machine, "the set-up of SPIM3 is wrong"); if (p < 0x20000000 || p + n > 0x20040000) Board.Fault(machine, $"SPIM3 can only use the RAM, and not {p:X}");
        if (!power || Dead) { t.Start(n * .5, () => Event(6)); return; }
        spimOwns = true; var d = send ? machine.SystemBus.ReadBytes((ulong)p, n) : new byte[n];
        for (int i = 0; i < 8 * n; i++) { bool b = send ? (d[i / 8] >> (7 - i % 8) & 1) != 0 : Dat; if (take && b) d[i / 8] |= (byte)(0x80 >> i % 8); if (send) { if (drivesDat) Board.Fault(machine, "the SP-1 and the memory chip both use the data line"); Take_(b); } NextOut(); }
        t.Start(n * .5, () => { spimOwns = false; if (take) machine.SystemBus.WriteBytes(d, (ulong)p); r[0x53C] = take ? (uint)n : 0; r[0x54C] = send ? (uint)n : 0; Event(6); });
      }
      else if (o == 0x14) { t.Stop(); spimOwns = false; Event(1); }
    }
    void Take_(bool b) { if (wants) Take(b); }
    protected override void Write(long o, uint v) { if (o == 0x500 && v == 0) { if (t.Busy) { t.Stop(); Board.Fault(machine, "SPIM3 goes off while it works"); } spimOwns = false; clk = Board.gpio.High(0, 6); } base.Write(o, v); }
  }
}
