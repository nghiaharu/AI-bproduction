using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("Xưởng Dựng Phim")]
[assembly: AssemblyDescription("Ứng dụng dựng phim Windows dựa trên OpenMontage")]
[assembly: AssemblyProduct("Xưởng Dựng Phim")]
[assembly: AssemblyVersion("2.3.1.0")]
[assembly: AssemblyFileVersion("2.3.1.0")]

internal static class Launcher
{
    [STAThread]
    private static void Main()
    {
        string folder = AppDomain.CurrentDomain.BaseDirectory;
        string python = Path.Combine(folder, ".runtime", "python", "pythonw.exe");
        try
        {
            if (!File.Exists(python))
            {
                throw new FileNotFoundException("Hãy giải nén đầy đủ thư mục ứng dụng trước khi mở chương trình.");
            }
            var start = new ProcessStartInfo(python, "-m workshop open");
            start.WorkingDirectory = folder;
            start.CreateNoWindow = true;
            start.UseShellExecute = false;
            Process.Start(start);
        }
        catch (Exception error)
        {
            MessageBox.Show(error.Message, "Xưởng Dựng Phim", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }
}
