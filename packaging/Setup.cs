using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Text;

class Setup {
    static void Run(string dir, string args) {
        var info = new ProcessStartInfo(Path.Combine(dir, "uv.exe"), args);
        info.WorkingDirectory = dir;
        info.UseShellExecute = false;
        info.EnvironmentVariables["UV_PYTHON_INSTALL_DIR"] = Path.Combine(dir, "runtime");
        using (var proc = Process.Start(info)) {
            proc.WaitForExit();
            if (proc.ExitCode != 0) throw new Exception("Dependency installation failed.");
        }
    }

    static int Main(string[] args) {
        Console.OutputEncoding = Encoding.UTF8;
        bool test = args.Length == 1 && args[0] == "--test";
        string dir = test ? Path.Combine(Environment.CurrentDirectory, "test-" + Guid.NewGuid().ToString("N").Substring(0,6))
                          : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "ContractLint-__CONTRACTLINT_VERSION__");
        try {
            Console.WriteLine("ContractLint __CONTRACTLINT_VERSION__ | " + dir);
            if (Directory.Exists(dir)) throw new Exception("Folder already exists. Move the existing folder before installing.");
            if (!test) {
                Console.WriteLine("Install ContractLint and download Python and packages? [y/N]");
                Console.WriteLine("Установить ContractLint и загрузить Python и зависимости? [y/N]");
                if (!String.Equals(Console.ReadLine(), "y", StringComparison.OrdinalIgnoreCase)) return 1;
            }
            Directory.CreateDirectory(dir);
            using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload"))
            using (var zip = new ZipArchive(stream, ZipArchiveMode.Read)) zip.ExtractToDirectory(dir);
            Run(dir, "venv --python 3.12 --managed-python .venv");
            Run(dir, @"pip install --python .venv\Scripts\python.exe -r requirements.txt");
            if (!test) {
                var link = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "ContractLint __CONTRACTLINT_VERSION__.lnk");
                if (!File.Exists(link)) {
                    dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
                    dynamic shortcut = shell.CreateShortcut(link);
                    shortcut.TargetPath = Path.Combine(dir, "ContractLint.cmd");
                    shortcut.WorkingDirectory = dir;
                    shortcut.Save();
                }
                Process.Start(new ProcessStartInfo(Path.Combine(dir, "ContractLint.cmd")) { WorkingDirectory = dir });
            }
            return 0;
        } catch (Exception ex) {
            Console.Error.WriteLine(ex.Message);
            if (!test) Console.ReadLine();
            return 1;
        }
    }
}
