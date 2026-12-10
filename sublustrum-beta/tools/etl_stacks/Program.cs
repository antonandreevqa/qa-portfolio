// Выборки CPU из трассы WPR (.etl) по процессу игры -> CSV со стеками.
//
//   etl_stacks <trace.etl> <out.csv> [--process Sublustrum.exe] [--frames 24]
//              [--symbols "srv*F:\symbols*https://msdl.microsoft.com/download/symbols;srv*F:\symbols*http://symbolserver.unity3d.com/"]
//
// Строка CSV: WallTime (ISO, локальное время), ThreadId, ThreadName, Stack —
// кадры стека от вершины вниз через " <- ", каждый "модуль!функция" (без символа — "модуль+0xсмещение").
// Символы UnityPlayer.dll и системных библиотек берутся с публичных серверов Unity и Microsoft;
// функции GameAssembly.dll (скрипты игры, IL2CPP) без PDB студии видны только смещением.
// Рядом пишется <out>.presents.csv — моменты Present игры из той же трассы (провайдер DXGI из профиля GPU),
// чтобы находить застрявшие кадры по одной шкале времени с выборками, без сдвига PresentMon до секунды.
using Microsoft.Windows.EventTracing;
using Microsoft.Windows.EventTracing.Symbols;
using System.Text;

if (args.Length < 2)
{
    Console.Error.WriteLine("etl_stacks <trace.etl> <out.csv> [--process Sublustrum.exe] [--frames 24] [--symbols path]");
    return 2;
}
string etl = args[0], outPath = args[1];
string process = "Sublustrum.exe";
int maxFrames = 24;
string symPath = @"srv*F:\symbols*https://msdl.microsoft.com/download/symbols;srv*F:\symbols*http://symbolserver.unity3d.com/";
for (int i = 2; i < args.Length - 1; i++)
{
    if (args[i] == "--process") process = args[++i];
    else if (args[i] == "--frames") maxFrames = int.Parse(args[++i]);
    else if (args[i] == "--symbols") symPath = args[++i];
}

using ITraceProcessor trace = TraceProcessor.Create(etl, new TraceProcessorSettings { AllowLostEvents = true });
var samples = trace.UseCpuSamplingData();
var generic = trace.UseGenericEvents();
var symbols = trace.UseSymbols();
trace.Process();

Console.Error.WriteLine("символы...");
// только модули процесса игры: иначе качаются символы всех процессов системы
await symbols.Result.LoadSymbolsAsync(new SymCachePath(@"F:\symbols\symcache"), new SymbolPath(symPath),
    new Progress<SymbolLoadingProgress>(p => { }), new[] { process }, null);

int n = 0;
using var w = new StreamWriter(outPath, false, new UTF8Encoding(false));
w.WriteLine("WallTime,ThreadId,ThreadName,Stack");
foreach (var s in samples.Result.Samples)
{
    if (s.Process == null || !string.Equals(s.Process.ImageName, process, StringComparison.OrdinalIgnoreCase)) continue;
    var sb = new StringBuilder();
    if (s.Stack != null)
    {
        int k = 0;
        foreach (var f in s.Stack.Frames)
        {
            if (k++ >= maxFrames) break;
            if (sb.Length > 0) sb.Append(" <- ");
            string mod = f.Image?.FileName ?? "?";
            string fn = f.Symbol?.FunctionName;
            if (fn != null) sb.Append(mod).Append('!').Append(fn);
            else if (f.Image != null) sb.Append(mod).Append("+0x").Append((f.Address.Value - f.Image.AddressRange.BaseAddress.Value).ToString("x"));
            else sb.Append("0x").Append(f.Address.Value.ToString("x"));
        }
    }
    string tname = s.Thread?.Name ?? "";
    w.Write(s.Timestamp.DateTimeOffset.ToLocalTime().ToString("yyyy-MM-ddTHH:mm:ss.ffffffzzz"));
    w.Write(',');
    w.Write(s.Thread?.Id ?? 0);
    w.Write(',');
    w.Write('"'); w.Write(tname.Replace("\"", "'")); w.Write('"');
    w.Write(',');
    w.Write('"'); w.Write(sb.ToString().Replace("\"", "'")); w.WriteLine('"');
    n++;
}
Console.Error.WriteLine($"выборок {process}: {n}");

// кадры по той же шкале времени, что и выборки: DXGI Present_Start (id 42) процесса игры
var dxgi = new Guid("CA11C036-0102-4A2D-A6AD-F03CFED5D3C9");
string presentsPath = Path.ChangeExtension(outPath, null) + ".presents.csv";
int np = 0;
using (var pw = new StreamWriter(presentsPath, false, new UTF8Encoding(false)))
{
    pw.WriteLine("WallTime,ThreadId");
    foreach (var e in generic.Result.Events)
    {
        if (e.ProviderId != dxgi || e.Id != 42) continue;
        if (e.Process == null || !string.Equals(e.Process.ImageName, process, StringComparison.OrdinalIgnoreCase)) continue;
        pw.Write(e.Timestamp.DateTimeOffset.ToLocalTime().ToString("yyyy-MM-ddTHH:mm:ss.ffffffzzz"));
        pw.Write(',');
        pw.WriteLine(e.Thread?.Id ?? 0);
        np++;
    }
}
Console.Error.WriteLine($"кадров (Present): {np} -> {presentsPath}");
return 0;
