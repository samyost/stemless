// The bootloader's part of the simulated SP-1: what it leaves behind when it starts the program at 0x20000. See sp1.cs.
using System; using System.Linq; using System.Reflection;
using Antmicro.Renode.Core; using Antmicro.Renode.Logging; using Antmicro.Renode.Peripherals; using Antmicro.Renode.Peripherals.CPU;

namespace Antmicro.Renode.Peripherals.SP1
{
  public class Bootloader : IDoubleWordPeripheral, IKnownSize {
    public Bootloader(IMachine m) { machine = m; } readonly IMachine machine; public long Size => 0x1000; public void Reset() { } public uint ReadDoubleWord(long o) => 0; public void WriteDoubleWord(long o, uint v) { }
    public int Starts { get; private set; } public string Updater { get; private set; } = "no"; public bool Watchdog { get; set; } = true; string log = "";
    public void PowerOn() { Board.gpio.PowerOn(); Board.power.PowerOn(); Start(); }
    public void Start() {                       // after each reset
      var cpu = (CortexM)machine.SystemBus.GetCPUs().First(); double t = machine.ElapsedVirtualTime.TimeElapsed.TotalSeconds;
      uint g = Board.power.ReadDoubleWord(0x51C); bool both = Board.panel.Held("T1") && Board.panel.Held("T4") && Board.panel.Usb; Starts++;
      Board.gpio.PowerOn();                     // the pins are inputs again after a reset
      if (g == 0x57 || both) { Updater = g == 0x57 ? "asked by the firmware" : "track 1 + track 4 with USB"; log += $"{t:F3} updater ({Updater}); "; cpu.IsHalted = true; Board.wdt.Stop(); return; }
      if (Watchdog && Board.wdt.ReadDoubleWord(0x400) == 0) { Board.wdt.WriteDoubleWord(0x504, 5 * 32768 - 1); Board.wdt.WriteDoubleWord(0x508, 1); Board.wdt.WriteDoubleWord(0, 1); }
      uint sp = machine.SystemBus.ReadDoubleWord(0x20000), pc = machine.SystemBus.ReadDoubleWord(0x20004);
      // the number of the interrupt for floating-point faults. Renode forgets it at a restart, and then each very small number in the sound starts interrupt 0
      ((Action<int>)typeof(CortexM).GetField("tlibSetFpuInterruptNumber", BindingFlags.NonPublic | BindingFlags.Instance).GetValue(cpu))(38);
      cpu.VectorTableOffset = 0x20000; cpu.SP = sp; cpu.PC = pc; cpu.IsHalted = false; log += $"{t:F3} start, reason {Board.power.ReadDoubleWord(0x400):X}; ";
    }
    public string History() => log;
  }
}
