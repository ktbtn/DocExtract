using System;
using System.IO;
using System.Diagnostics;
using System.Windows.Forms;
using System.Reflection;
[assembly:AssemblyTitle("智文识别")]
[assembly:AssemblyVersion("0.7.0.0")]
class Launcher {
    [STAThread]
    static int Main() {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        try {
            string temp = Directory.CreateDirectory(Path.Combine(root,".tmp")).FullName;
            var start = new ProcessStartInfo(Path.Combine(root,@"runtime\pythonw.exe"), "-s -B -X utf8 -m docextract.desktop");
            start.WorkingDirectory = root;
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            foreach (var key in new[]{"PYTHONHOME","PYTHONPATH","QT_PLUGIN_PATH","QT_QPA_PLATFORM_PLUGIN_PATH"})
                start.EnvironmentVariables.Remove(key);
            foreach (var key in new[]{"VSCMD_SKIP_SENDTELEMETRY","DOTNET_CLI_TELEMETRY_OPTOUT","PYTHONNOUSERSITE","PYTHONDONTWRITEBYTECODE","PYTHONUTF8"})
                start.EnvironmentVariables[key]="1";
            start.EnvironmentVariables["TEMP"]=start.EnvironmentVariables["TMP"]=temp;
            start.EnvironmentVariables["PADDLE_HOME"]=Path.Combine(root,".cache");
            using(var child=Process.Start(start)){
                child.WaitForExit();
                if(child.ExitCode!=0) throw new Exception("请检查软件是否已打开、文件是否完整，以及 logs 目录中的运行记录。");
            }
            return 0;
        } catch(Exception exc) {
            MessageBox.Show(exc.Message,"智文识别",MessageBoxButtons.OK,MessageBoxIcon.Warning);
            return 1;
        }
    }
}
