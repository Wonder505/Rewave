using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Win32;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal static class Program
{
    [STAThread]
    private static void Main(string[] args)
    {
        using (var instance = new Mutex(true, @"Local\RewaveDesktop", out bool firstInstance))
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            // Before anything is shown, this message included.
            L.Load(RewaveWindow.GetDataFolder());
            if (!firstInstance)
            {
                MessageBox.Show(L.T("Rewave уже открыт.", "Rewave is already open."), "Rewave");
                return;
            }
            // --cuda forgets an earlier switch to the CPU engine and tries CUDA again.
            bool forceCuda = args.Contains("--cuda");
            if (forceCuda) RewaveWindow.SaveBackendPreference(null);
            bool preferCpu = args.Contains("--cpu") || (!forceCuda && RewaveWindow.SavedBackendPreference() == "cpu");
            Application.Run(new RewaveWindow(preferCpu, args.Contains("--browser")));
        }
    }
}

internal sealed class RewaveWindow : Form
{
    private readonly string appFolder = AppDomain.CurrentDomain.BaseDirectory.TrimEnd(Path.DirectorySeparatorChar);
    private readonly string dataFolder = GetDataFolder();
    private bool preferCpu;
    private readonly bool browserMode;
    private readonly Label title = new Label();
    private readonly Label hardware = new Label();
    private readonly Label stage = new Label();
    private readonly Label status = new Label();
    private readonly Label brandName = new Label();
    private readonly Label intro = new Label();
    private readonly PillButton retry = new PillButton(primary: true);
    private readonly PillButton useCpu = new PillButton(primary: false);
    private readonly PillButton logToggle = new PillButton(primary: false);
    private readonly Queue<string> backendErrors = new Queue<string>();
    private readonly TextBox log = new TextBox();
    private readonly StartupProgress activity = new StartupProgress();
    private readonly Panel splash = new Panel();
    private readonly FlowLayoutPanel content = new FlowLayoutPanel();
    private readonly FlowLayoutPanel actions = new FlowLayoutPanel();
    private readonly WebView2 view = new WebView2();
    private Palette palette;
    private readonly HashSet<string> downloads = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
    private Process backend;
    private Process provisioning;
    private Uri studioAddress;
    private string engineMarker;
    private bool repairing;
    private bool repairRequested;
    private bool closing;

    private const string SettingsKey = @"Software\Rewave";

    internal static string SavedBackendPreference()
    {
        using (var key = Registry.CurrentUser.OpenSubKey(SettingsKey))
            return key?.GetValue("Backend") as string;
    }

    internal static void SaveBackendPreference(string backend)
    {
        try
        {
            using (var key = Registry.CurrentUser.CreateSubKey(SettingsKey))
            {
                if (backend == null) key.DeleteValue("Backend", false);
                else key.SetValue("Backend", backend);
            }
        }
        catch (UnauthorizedAccessException) { }
        catch (IOException) { }
    }

    internal static string GetDataFolder()
    {
        using (var key = Registry.CurrentUser.OpenSubKey(SettingsKey))
        {
            string configured = key?.GetValue("DataDir") as string;
            if (!string.IsNullOrWhiteSpace(configured) && Path.IsPathRooted(configured))
                return configured;
        }
        return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Rewave", "managed");
    }

    public RewaveWindow(bool preferCpu, bool browserMode)
    {
        this.preferCpu = preferCpu;
        this.browserMode = browserMode;
        Text = "Rewave";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        StartPosition = FormStartPosition.CenterScreen;
        ClientSize = new Size(1120, 790);
        MinimumSize = new Size(960, 640);
        AutoScaleMode = AutoScaleMode.Dpi;
        palette = Palette.For(Palette.PrefersDark(dataFolder));
        BackColor = palette.Background;

        view.Dock = DockStyle.Fill;
        view.Visible = false;
        // No white flash while the page loads.
        view.DefaultBackgroundColor = palette.Background;
        Controls.Add(view);

        // A quiet, centred column in the colours of the studio page.
        const int column = 460;
        splash.Dock = DockStyle.Fill;
        splash.AutoScroll = true;
        content.AutoSize = true;
        content.AutoSizeMode = AutoSizeMode.GrowAndShrink;
        content.FlowDirection = FlowDirection.TopDown;
        content.WrapContents = false;
        content.Padding = new Padding(24);
        content.Margin = Padding.Empty;
        var width = new Panel { Width = column, Height = 0, Margin = Padding.Empty };
        var brandIcon = new PictureBox { Size = new Size(76, 76), SizeMode = PictureBoxSizeMode.Zoom,
            Margin = new Padding(0, 0, 0, 16), Anchor = AnchorStyles.None, AccessibleName = "Rewave" };
        using (var stream = typeof(RewaveWindow).Assembly.GetManifestResourceStream("Rewave.StartupIcon.png"))
            if (stream != null) using (var iconImage = Image.FromStream(stream)) brandIcon.Image = new Bitmap(iconImage);
        Centered(brandName, "Rewave", new Font("Segoe UI Semibold", 21), new Padding(0, 0, 0, 2));
        Centered(intro, "", new Font("Segoe UI", 10), new Padding(0, 0, 0, 34));
        Centered(title, L.T("Подготавливаем студию", "Getting the studio ready"), new Font("Segoe UI Semibold", 12.5f), new Padding(0, 0, 0, 6));
        Centered(hardware, "", new Font("Segoe UI", 9), new Padding(0, 0, 0, 18));
        Centered(stage, "", new Font("Segoe UI Semibold", 9), new Padding(0, 0, 0, 6));
        stage.Visible = false;
        Centered(status, "", new Font("Segoe UI", 9.75f), new Padding(0, 0, 0, 16));
        activity.Size = new Size(360, 5);
        activity.Style = ProgressBarStyle.Marquee;
        activity.Margin = new Padding(0, 0, 0, 26);
        activity.Anchor = AnchorStyles.None;
        logToggle.Visible = false;
        logToggle.Click += (_, __) => {
            log.Visible = !log.Visible;
            logToggle.Text = LogToggleText();
            CenterSplash();
        };
        log.ReadOnly = true;
        log.Multiline = true;
        log.WordWrap = false;
        log.ScrollBars = ScrollBars.Both;
        log.Size = new Size(column, 140);
        log.Font = new Font("Consolas", 9);
        log.BorderStyle = BorderStyle.FixedSingle;
        log.Margin = new Padding(0, 18, 0, 0);
        log.Visible = false;
        retry.Visible = false;
        retry.Click += async (_, __) => await OpenAsync();
        useCpu.Visible = false;
        useCpu.Click += async (_, __) => await SwitchToCpuAsync();
        actions.AutoSize = true;
        actions.WrapContents = false;
        actions.Margin = Padding.Empty;
        actions.Anchor = AnchorStyles.None;
        actions.Controls.AddRange(new Control[] { retry, useCpu, logToggle });
        content.Controls.AddRange(new Control[] { width, brandIcon, brandName, intro, title, hardware, stage, status, activity, actions, log });
        splash.Controls.Add(content);
        Controls.Add(splash);
        ApplyLanguage();
        ApplyPalette(palette);
        content.SizeChanged += (_, __) => CenterSplash();
        splash.SizeChanged += (_, __) => CenterSplash();
        Shown += async (_, __) => {
            WindowChrome.SetTheme(Handle, palette);
            await OpenAsync();
        };
    }

    private static void Centered(Label label, string text, Font font, Padding margin)
    {
        label.Text = text;
        label.AutoSize = true;
        label.MaximumSize = new Size(460, 0);
        label.TextAlign = ContentAlignment.TopCenter;
        label.Font = font;
        label.Margin = margin;
        label.Anchor = AnchorStyles.None;
    }

    // The text that stays while the window is open; the rest is set where it changes.
    private void ApplyLanguage()
    {
        intro.Text = L.T("Восстановление звука — локально и бесплатно.", "Audio restoration, local and free.");
        logToggle.Text = LogToggleText();
        log.AccessibleName = L.T("Логи установки", "Setup log");
        activity.AccessibleName = L.T("Ход подготовки Rewave", "Rewave setup progress");
        retry.Text = L.T("Повторить", "Try Again");
        useCpu.Text = L.T("Использовать CPU", "Use CPU");
    }

    private string LogToggleText() => log.Visible ? L.T("Свернуть логи", "Hide Log") : L.T("Показать логи", "Show Log");

    // The page may have switched the language since the start; it saves it in the
    // studio settings.
    private void ReloadLanguage()
    {
        L.Load(dataFolder);
        ApplyLanguage();
    }

    private void ApplyPalette(Palette colors)
    {
        palette = colors;
        BackColor = splash.BackColor = content.BackColor = actions.BackColor = colors.Background;
        foreach (Control control in content.Controls) control.BackColor = colors.Background;
        brandName.ForeColor = title.ForeColor = status.ForeColor = colors.Text;
        intro.ForeColor = hardware.ForeColor = stage.ForeColor = colors.Secondary;
        log.BackColor = colors.LogBack;
        log.ForeColor = colors.Text;
        activity.Palette = colors;
        foreach (PillButton button in new[] { retry, useCpu, logToggle }) button.Palette = colors;
        view.DefaultBackgroundColor = colors.Background;
    }

    private void CenterSplash()
    {
        content.Left = Math.Max(0, (splash.ClientSize.Width - content.Width) / 2);
        content.Top = Math.Max(0, (splash.ClientSize.Height - content.Height) / 2 - 20);
    }

    private async Task OpenAsync()
    {
        ReloadLanguage();
        retry.Visible = false;
        useCpu.Visible = false;
        title.Text = L.T("Подготавливаем студию", "Getting the studio ready");
        hardware.Text = "";
        stage.Visible = false;
        activity.Visible = true;
        activity.Style = ProgressBarStyle.Marquee;
        status.Text = L.T("Определяем устройство…", "Checking your hardware…");
        CenterSplash();
        string flavor = null;
        try
        {
            string gpu = preferCpu ? null : await Task.Run(DetectNvidia);
            if (closing) return;
            flavor = gpu == null ? "cpu" : "cu128";
            hardware.Text = gpu == null
                ? L.T("Обработка на CPU. Восстановление звука будет медленнее, чем на NVIDIA с CUDA.",
                    "Running on the CPU. Restoring audio is slower than on an NVIDIA GPU with CUDA.")
                : L.T($"{gpu} · будет использован движок CUDA 12.8.", $"{gpu} · using the CUDA 12.8 engine.");
            string engine = Path.Combine(dataFolder, "engines", flavor);
            string python = Path.Combine(engine, "Scripts", "python.exe");
            string model = Path.Combine(dataFolder, "models", "apollo.bin");
            string marker = Path.Combine(engine, "ready");
            engineMarker = marker;
            if (repairRequested || !File.Exists(python) || !File.Exists(model) || new FileInfo(model).Length != 66541845L ||
                !File.Exists(marker) || File.ReadAllText(marker).Trim() != ExpectedEngineMarker(flavor))
            {
                title.Text = repairRequested ? L.T("Переустанавливаем движок", "Reinstalling the engine")
                    : L.T("Готовим всё к работе", "Setting things up");
                logToggle.Visible = true;
                await ProvisionAsync(flavor, false, repairRequested);
                repairRequested = false;
            }
            if (closing) return;

            stage.Visible = false;
            title.Text = L.T("Почти готово", "Almost ready");
            status.Text = L.T("Открываем студию…", "Opening the studio…");
            activity.Style = ProgressBarStyle.Marquee;
            var address = await StartBackendAsync(python, model);
            studioAddress = address;
            if (closing) return;
            if (browserMode)
            {
                Process.Start(new ProcessStartInfo(address.AbsoluteUri) { UseShellExecute = true });
                title.Text = L.T("Rewave в браузере", "Rewave is in your browser");
                status.Text = L.T("Rewave открыт в браузере. Закройте это окно, чтобы остановить обработку.",
                    "Rewave is open in your browser. Close this window to stop processing.");
                activity.Visible = false;
                CenterSplash();
                return;
            }

            if (view.CoreWebView2 == null)
            {
                var environment = await OpenWebViewAsync(flavor);
                if (closing) return;
                await view.EnsureCoreWebView2Async(environment);
                if (closing) return;
                var surface = view.CoreWebView2;
                surface.Settings.AreDevToolsEnabled = false;
                surface.Settings.AreDefaultContextMenusEnabled = false;
                // F5 or Ctrl+R would reload the page and lose the queue, which lives only there.
                surface.Settings.AreBrowserAcceleratorKeysEnabled = false;
                surface.ProcessFailed += WebViewFailed;
                surface.NewWindowRequested += (_, args) => {
                    args.Handled = true;
                    if (!IsExternalLink(args.Uri)) return;
                    try { Process.Start(new ProcessStartInfo(args.Uri) { UseShellExecute = true }); }
                    catch (System.ComponentModel.Win32Exception) { }
                };
                surface.NavigationStarting += (_, args) => args.Cancel = !IsStudioAddress(args.Uri);
                surface.DownloadStarting += SaveWave;
                surface.WebMessageReceived += WindowMessage;
            }
            view.Source = address;
            splash.Visible = false;
            view.Visible = true;
        }
        catch (Exception error) when (!closing)
        {
            StopBackend();
            ShowFailure(L.T("Не удалось запустить Rewave", "Rewave couldn’t start"), error.Message, canRetry: true);
            // nvidia-smi can answer while CUDA 12.8 still cannot run on this
            // card or driver. Offer the engine that works everywhere.
            useCpu.Visible = flavor == "cu128";
            if (useCpu.Visible) status.Text += L.T("\n\nЕсли видеокарта или драйвер не подходят для CUDA 12.8, используйте CPU-версию.",
                "\n\nIf your graphics card or driver can’t run CUDA 12.8, use the CPU instead.");
            CenterSplash();
        }
        catch (Exception) when (closing) { }
    }

    private void ShowFailure(string heading, string message, bool canRetry)
    {
        view.Visible = false;
        splash.Visible = true;
        stage.Visible = false;
        activity.Visible = false;
        retry.Visible = canRetry;
        logToggle.Visible = true;
        WindowChrome.SetProgress(Handle, "off");
        title.Text = heading;
        status.Text = message;
        AppendLog(message);
        CenterSplash();
    }

    private async Task SwitchToCpuAsync()
    {
        preferCpu = true;
        SaveBackendPreference("cpu");
        // Free the space taken by the CUDA engine that could not start.
        string failed = Path.Combine(dataFolder, "engines", "cu128");
        await Task.Run(() => {
            try
            {
                if (Directory.Exists(failed) && !new DirectoryInfo(failed).Attributes.HasFlag(FileAttributes.ReparsePoint))
                    Directory.Delete(failed, true);
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        });
        await OpenAsync();
    }

    private string ExpectedEngineMarker(string flavor)
    {
        // Must match prepare-runtime.ps1: the lock defines the engine.
        using (var sha = System.Security.Cryptography.SHA256.Create())
        using (var stream = File.OpenRead(Path.Combine(appFolder, "requirements.lock")))
            return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "").Substring(0, 16).ToLowerInvariant()
                + ":" + flavor;
    }

    private void WebViewFailed(object sender, CoreWebView2ProcessFailedEventArgs args)
    {
        if (closing) return;
        if (args.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited
            || args.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessUnresponsive)
        {
            BeginInvoke(new Action(() => view.CoreWebView2?.Reload()));
            return;
        }
        if (args.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited)
            BeginInvoke(new Action(() => {
                ReloadLanguage();
                ShowFailure(L.T("Окно Rewave перестало работать", "The Rewave window stopped working"),
                    L.T("Компонент окна Windows завершился. Закройте Rewave и откройте его снова.",
                        "The Windows web component quit. Close Rewave and open it again."), canRetry: false);
            }));
    }

    // Links the page may open in the browser: the project and its releases,
    // the author, and the tip services of SUPPORT_LINKS in look2hear/studio_project.py.
    private static readonly HashSet<string> ExternalHosts = new HashSet<string>(StringComparer.OrdinalIgnoreCase) {
        "github.com", "t.me", "creativecommons.org", "huggingface.co", "arxiv.org",
        "boosty.to", "ko-fi.com", "buymeacoffee.com", "www.buymeacoffee.com", "www.donationalerts.com",
        "pay.cloudtips.ru", "yoomoney.ru", "www.patreon.com", "patreon.com", "pay.kaspi.kz",
    };

    private static bool IsExternalLink(string value) => Uri.TryCreate(value, UriKind.Absolute, out Uri address)
        && address.Scheme == Uri.UriSchemeHttps && address.IsDefaultPort && string.IsNullOrEmpty(address.UserInfo)
        && ExternalHosts.Contains(address.Host);

    private bool IsStudioAddress(string value) => studioAddress != null && Uri.TryCreate(value, UriKind.Absolute, out Uri address)
        && address.GetLeftPart(UriPartial.Authority) == studioAddress.GetLeftPart(UriPartial.Authority);

    private void WindowMessage(object sender, CoreWebView2WebMessageReceivedEventArgs args)
    {
        if (!IsStudioAddress(args.Source)) return;
        string command;
        try { command = args.TryGetWebMessageAsString(); }
        catch (ArgumentException) { return; }
        if (command == "theme-dark" || command == "theme-light")
        {
            ApplyPalette(Palette.For(command == "theme-dark"));
            WindowChrome.SetTheme(Handle, palette);
            return;
        }
        if (command.StartsWith("progress:", StringComparison.Ordinal))
        {
            WindowChrome.SetProgress(Handle, command.Substring("progress:".Length));
            return;
        }
        if (command == "attention")
        {
            if (ActiveForm != this) WindowChrome.Flash(Handle);
            return;
        }
        if (command != "choose-folder" && command != "choose-checkpoint") return;
        BeginInvoke(new Action(() => {
            if (closing) return;
            ReloadLanguage();
            if (command == "choose-folder")
            {
                using (var dialog = new FolderBrowserDialog { Description = L.T("Папка экспорта Rewave", "Rewave export folder") })
                    if (dialog.ShowDialog(this) == DialogResult.OK)
                        view.CoreWebView2.PostWebMessageAsString("folder:" + dialog.SelectedPath);
            }
            else
            {
                using (var dialog = new OpenFileDialog {
                    Title = L.T("Совместимые веса Apollo", "Compatible Apollo weights"),
                    Filter = L.T("Чекпоинты PyTorch", "PyTorch checkpoints") + "|*.bin;*.pt;*.pth;*.ckpt",
                    CheckFileExists = true,
                })
                    if (dialog.ShowDialog(this) == DialogResult.OK)
                        view.CoreWebView2.PostWebMessageAsString("checkpoint:" + dialog.FileName);
            }
        }));
    }

    private async Task ReinstallAsync()
    {
        if (closing || repairing || engineMarker == null) return;
        repairing = true;
        try
        {
            StopBackend();
            File.Delete(engineMarker);
            repairRequested = true;
            view.Visible = false;
            splash.Visible = true;
            await OpenAsync();
        }
        finally { repairing = false; }
    }

    private static string DetectNvidia()
    {
        string[] candidates = {
            Path.Combine(Environment.SystemDirectory, "nvidia-smi.exe"),
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
                "NVIDIA Corporation", "NVSMI", "nvidia-smi.exe"),
        };
        foreach (string executable in candidates.Where(File.Exists))
        {
            try
            {
                using (var process = Process.Start(new ProcessStartInfo(
                    executable, "--query-gpu=name --format=csv,noheader") {
                    UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true,
                }))
                {
                    if (!process.WaitForExit(4000)) { process.Kill(); continue; }
                    if (process.ExitCode == 0)
                    {
                        string device = process.StandardOutput.ReadLine()?.Trim();
                        if (!string.IsNullOrWhiteSpace(device)) return device;
                    }
                }
            }
            catch (System.ComponentModel.Win32Exception) { }
            catch (InvalidOperationException) { }
        }
        return null;
    }

    private async Task<CoreWebView2Environment> OpenWebViewAsync(string flavor)
    {
        string folder = Path.Combine(dataFolder, "webview");
        try { return await CoreWebView2Environment.CreateAsync(userDataFolder: folder); }
        catch (WebView2RuntimeNotFoundException)
        {
            logToggle.Visible = true;
            await ProvisionAsync(flavor, true);
            return await CoreWebView2Environment.CreateAsync(userDataFolder: folder);
        }
    }

    private void SaveWave(object sender, CoreWebView2DownloadStartingEventArgs args)
    {
        args.Handled = true;
        string suggested = args.ResultFilePath;
        string target = suggested;
        for (int copy = 2; File.Exists(target) || Directory.Exists(target) || downloads.Contains(target); copy++)
        {
            string fileName = $"{Path.GetFileNameWithoutExtension(suggested)} ({copy}){Path.GetExtension(suggested)}";
            target = Path.Combine(Path.GetDirectoryName(suggested), fileName);
        }
        args.ResultFilePath = target;
        downloads.Add(target);
        var download = args.DownloadOperation;
        download.StateChanged += (_, __) => {
            var state = download.State;
            if (state == CoreWebView2DownloadState.InProgress) return;
            downloads.Remove(target);
            if (closing) return;
            view.CoreWebView2.PostWebMessageAsString(state == CoreWebView2DownloadState.Completed
                ? "saved:" + target : "save-error");
        };
    }

    private ProcessStartInfo ChildInfo(string executable, string arguments)
    {
        return new ProcessStartInfo(executable, arguments) {
            WorkingDirectory = appFolder, UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardOutput = true, RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
        };
    }

    private async Task ProvisionAsync(string flavor, bool webviewOnly, bool repair = false)
    {
        status.Text = webviewOnly ? L.T("Устанавливаем компонент окна Windows…", "Installing the Windows web component…")
            : L.T("Подготавливаем движок Apollo…", "Preparing the Apollo engine…");
        string shell = Path.Combine(Environment.SystemDirectory, "WindowsPowerShell", "v1.0", "powershell.exe");
        string arguments = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File \""
            + Path.Combine(appFolder, "prepare-runtime.ps1") + "\" -Backend " + flavor
            + (webviewOnly ? " -WebView" : "") + (repair ? " -Repair" : "");
        using (var process = new Process { StartInfo = ChildInfo(shell, arguments) })
        {
            process.StartInfo.EnvironmentVariables["REWAVE_DATA_DIR"] = dataFolder;
            provisioning = process;
            process.ErrorDataReceived += (_, line) => ReceiveSetupLine(line.Data, flavor);
            process.OutputDataReceived += (_, line) => ReceiveSetupLine(line.Data, flavor);
            process.Start();
            process.BeginOutputReadLine();
            process.BeginErrorReadLine();
            await Task.Run(() => process.WaitForExit());
            provisioning = null;
            if (process.ExitCode != 0 && !closing)
                throw new InvalidOperationException(L.T(
                    "Установка прервалась. Подробности можно открыть в логах. Для новой попытки нажмите «Повторить».",
                    "Setup didn’t finish. Open the log for details, or click Try Again."));
        }
    }

    private void ReceiveSetupLine(string line, string flavor)
    {
        if (line == null || closing) return;
        try { BeginInvoke(new Action(() => ShowSetupLine(line, flavor))); }
        catch (InvalidOperationException) { }
    }

    private void AppendLog(string line)
    {
        if (log.TextLength > 24000) log.Text = log.Text.Substring(log.TextLength - 16000);
        log.AppendText(line + Environment.NewLine);
    }

    private void ShowSetupLine(string line, string flavor)
    {
        const string prefix = "REWAVE_PROGRESS:";
        if (!line.StartsWith(prefix, StringComparison.Ordinal))
        {
            AppendLog(line);
            return;
        }
        string[] fields = line.Substring(prefix.Length).Split('|');
        if (fields.Length != 5 || !int.TryParse(fields[0], out int step) || !int.TryParse(fields[1], out int percent)
            || !long.TryParse(fields[3], out long transferred) || !long.TryParse(fields[4], out long total)) return;
        string device = flavor == "cu128" ? "CUDA" : "CPU";
        string[] labels = {
            L.T("Компонент окна Windows", "Windows web component"),
            L.T("Менеджер окружения", "Environment manager"),
            L.T("Изолированный Python", "Private Python"),
            L.T("Зависимости Rewave", "Rewave dependencies"),
            L.T($"Загрузка PyTorch для {device}", $"Downloading PyTorch for {device}"),
            L.T($"Установка и проверка {device}", $"Installing and testing {device}"),
            L.T("Веса Apollo", "Apollo weights"),
        };
        if (step < 0 || step >= labels.Length) return;
        stage.Text = step == 0 ? labels[0] : L.T($"Этап {step} из 6  ·  {labels[step]}", $"Step {step} of 6  ·  {labels[step]}");
        stage.Visible = true;
        activity.Style = percent < 0 ? ProgressBarStyle.Marquee : ProgressBarStyle.Continuous;
        if (percent >= 0) activity.Value = Math.Min(100, percent);
        string action;
        switch (fields[2])
        {
            case "connect": action = L.T("Соединяемся с сервером", "Connecting to the server"); break;
            case "verify": action = L.T("Проверяем контрольную сумму", "Verifying the download"); break;
            case "cached": action = L.T("Файл уже загружен", "Already downloaded"); break;
            case "done": action = L.T("Готово", "Done"); break;
            case "install": action = L.T("Устанавливаем…", "Installing…"); break;
            default: action = L.T("Скачиваем", "Downloading"); break;
        }
        string bytes = total > 0 ? string.Format(L.Culture, L.T("  ·  {0:N1} из {1:N1} МиБ", "  ·  {0:N1} of {1:N1} MB"),
            transferred / 1048576.0, total / 1048576.0) : "";
        status.Text = percent < 0 ? action : $"{action}  ·  {percent}%{bytes}";
    }

    private async Task<Uri> StartBackendAsync(string python, string model)
    {
        var ready = new TaskCompletionSource<Uri>(TaskCreationOptions.RunContinuationsAsynchronously);
        string errors = null;
        var child = new Process {
            StartInfo = ChildInfo(python, "-B -u -E -s -X utf8 app.py --no-browser --close-with-stdin --studio-dir \""
                + Path.Combine(dataFolder, "studio") + "\""),
            EnableRaisingEvents = true,
        };
        child.StartInfo.RedirectStandardInput = true;
        child.StartInfo.EnvironmentVariables["HF_HOME"] = Path.Combine(dataFolder, "cache", "huggingface");
        child.StartInfo.EnvironmentVariables["HF_HUB_OFFLINE"] = "1";
        child.StartInfo.EnvironmentVariables["REWAVE_CHECKPOINT"] = model;
        string temp = Path.Combine(dataFolder, "temp");
        Directory.CreateDirectory(temp);
        child.StartInfo.EnvironmentVariables["TEMP"] = temp;
        child.StartInfo.EnvironmentVariables["TMP"] = temp;
        foreach (string variable in child.StartInfo.EnvironmentVariables.Keys.Cast<string>()
            .Where(name => name.StartsWith("CUDA_PATH", StringComparison.OrdinalIgnoreCase) || name == "CUDA_HOME").ToArray())
            child.StartInfo.EnvironmentVariables.Remove(variable);
        child.OutputDataReceived += (_, line) => {
            const string prefix = "Rewave: ";
            if (line.Data == "Rewave repair" && !closing)
            {
                try { BeginInvoke(new Action(async () => await ReinstallAsync())); }
                catch (InvalidOperationException) { }
                return;
            }
            if (line.Data != null && line.Data.StartsWith(prefix, StringComparison.Ordinal)
                && Uri.TryCreate(line.Data.Substring(prefix.Length), UriKind.Absolute, out Uri uri)
                && uri.Scheme == "http" && uri.Host == "127.0.0.1") ready.TrySetResult(uri);
        };
        child.ErrorDataReceived += (_, line) => {
            if (string.IsNullOrWhiteSpace(line.Data)) return;
            lock (backendErrors)
            {
                errors = line.Data;
                backendErrors.Enqueue(line.Data);
                while (backendErrors.Count > 40) backendErrors.Dequeue();
            }
        };
        child.Exited += (_, __) => {
            if (ready.TrySetException(new InvalidOperationException(
                L.T("Движок Rewave завершился при запуске.\n", "The Rewave engine quit while starting.\n") + errors)))
                return;  // Still starting: OpenAsync reports it.
            if (closing || child != backend) return;  // Stopped on purpose.
            try { BeginInvoke(new Action(() => BackendStopped(child))); }
            catch (InvalidOperationException) { }
        };
        lock (backendErrors) backendErrors.Clear();
        backend = child;
        child.Start();
        child.BeginOutputReadLine();
        child.BeginErrorReadLine();
        // The first import of PyTorch with CUDA can take a long time on a cold disk.
        if (await Task.WhenAny(ready.Task, Task.Delay(TimeSpan.FromSeconds(120))) != ready.Task)
            throw new TimeoutException(L.T("Движок Rewave не ответил вовремя. Попробуйте запустить приложение ещё раз.",
                "The Rewave engine took too long to respond. Try opening the app again."));
        return await ready.Task;
    }

    private void BackendStopped(Process child)
    {
        if (closing || child != backend) return;
        backend = null;
        lock (backendErrors)
            foreach (string line in backendErrors) AppendLog(line);
        ReloadLanguage();
        ShowFailure(L.T("Движок Rewave остановился", "The Rewave engine stopped"),
            L.T("Движок неожиданно завершил работу. Нажмите «Повторить», чтобы запустить его снова. Подробности — в логах.",
                "The engine quit unexpectedly. Click Try Again to restart it. Details are in the log."),
            canRetry: true);
    }

    private void StopBackend()
    {
        var process = backend;
        backend = null;  // Its exit is expected now.
        StopProcess(process, closeInput: true);
    }

    protected override void OnFormClosed(FormClosedEventArgs e)
    {
        closing = true;
        StopProcess(backend, closeInput: true);
        StopProcess(provisioning);
        base.OnFormClosed(e);
    }

    private static void StopProcess(Process process, bool closeInput = false)
    {
        if (process == null) return;
        try
        {
            if (!process.HasExited)
            {
                if (closeInput)
                {
                    process.StandardInput.Close();
                    if (process.WaitForExit(3000)) return;
                }
                string tool = Path.Combine(Environment.SystemDirectory, "taskkill.exe");
                using (var stop = Process.Start(new ProcessStartInfo(tool, $"/PID {process.Id} /T /F") {
                    UseShellExecute = false, CreateNoWindow = true,
                })) stop.WaitForExit(3000);
            }
        }
        catch (InvalidOperationException) { }
        catch (IOException) { }
        catch (System.ComponentModel.Win32Exception) { }
    }
}
