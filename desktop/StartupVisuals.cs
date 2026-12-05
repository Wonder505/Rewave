using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using Microsoft.Win32;

// One value of the settings the studio page saves, for the window to follow
// before the page is loaded. Null when the file or the value is missing.
internal static class StudioSettings
{
    public static string Read(string dataFolder, string name, string pattern)
    {
        try
        {
            // Shared, so the engine can replace the file while it is being read.
            using (var stream = new FileStream(Path.Combine(dataFolder, "studio", "config.json"),
                FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
            using (var reader = new StreamReader(stream))
            {
                Match match = Regex.Match(reader.ReadToEnd(), "\"" + name + "\"\\s*:\\s*\"(" + pattern + ")\"");
                return match.Success ? match.Groups[1].Value : null;
            }
        }
        catch (IOException) { return null; }
        catch (UnauthorizedAccessException) { return null; }
    }
}

// The language of the window's own text, by the same rule as the page: the
// studio setting, and for "auto" the Windows display language.
internal static class L
{
    private static readonly string[] RussianSystems = { "ru", "be", "kk", "ky", "tg" };

    public static bool Russian { get; private set; } = SystemIsRussian();

    public static void Load(string dataFolder)
    {
        string language = StudioSettings.Read(dataFolder, "language", "auto|en|ru");
        Russian = language == "ru" || (language != "en" && SystemIsRussian());
    }

    private static bool SystemIsRussian() =>
        Array.IndexOf(RussianSystems, CultureInfo.CurrentUICulture.TwoLetterISOLanguageName) >= 0;

    public static string T(string ru, string en) => Russian ? ru : en;

    // Numbers as the page writes them.
    public static CultureInfo Culture => CultureInfo.GetCultureInfo(Russian ? "ru-RU" : "en-US");
}

// The colours of the studio page, so the startup screen and the window frame
// match it in either theme.
internal sealed class Palette
{
    public Color Background, Text, Secondary, Track, Ink, InkText, Line, Hover, LogBack;
    public bool Dark;

    public static Palette For(bool dark) => dark
        ? new Palette {
            Dark = true, Background = Color.FromArgb(16, 16, 16), Text = Color.FromArgb(243, 245, 247),
            Secondary = Color.FromArgb(143, 143, 143), Track = Color.FromArgb(44, 44, 44),
            Ink = Color.FromArgb(243, 245, 247), InkText = Color.FromArgb(10, 10, 10),
            Line = Color.FromArgb(52, 52, 52), Hover = Color.FromArgb(30, 30, 30), LogBack = Color.FromArgb(24, 24, 24),
        }
        : new Palette {
            Dark = false, Background = Color.FromArgb(250, 250, 250), Text = Color.FromArgb(10, 10, 10),
            Secondary = Color.FromArgb(107, 107, 107), Track = Color.FromArgb(229, 229, 229),
            Ink = Color.FromArgb(10, 10, 10), InkText = Color.White,
            Line = Color.FromArgb(222, 222, 222), Hover = Color.FromArgb(240, 240, 240), LogBack = Color.White,
        };

    // The studio theme saved by the page; "system" follows Windows.
    public static bool PrefersDark(string dataFolder)
    {
        string theme = StudioSettings.Read(dataFolder, "theme", "dark|light|system");
        if (theme == "dark") return true;
        if (theme == "light") return false;
        try
        {
            using (var key = Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"))
                return !(key?.GetValue("AppsUseLightTheme") is int light && light == 1);
        }
        catch (System.Security.SecurityException) { return true; }
    }
}

// Native touches: title bar colours, taskbar progress, a flash when work
// finishes while the window is in the background.
internal static class WindowChrome
{
    [ComImport, Guid("ea1afb91-9e28-4b86-90e9-9e9f8a5eefaf"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface ITaskbarList3
    {
        // ITaskbarList and ITaskbarList2, in vtable order.
        void HrInit();
        void AddTab(IntPtr window);
        void DeleteTab(IntPtr window);
        void ActivateTab(IntPtr window);
        void SetActiveAlt(IntPtr window);
        void MarkFullscreenWindow(IntPtr window, [MarshalAs(UnmanagedType.Bool)] bool fullscreen);
        void SetProgressValue(IntPtr window, ulong completed, ulong total);
        void SetProgressState(IntPtr window, int state);
    }

    [ComImport, Guid("56FDF344-FD6D-11d0-958A-006097C9A090"), ClassInterface(ClassInterfaceType.None)]
    private class TaskbarList { }

    [StructLayout(LayoutKind.Sequential)]
    private struct FlashInfo
    {
        public uint Size;
        public IntPtr Window;
        public uint Flags;
        public uint Count;
        public uint Timeout;
    }

    [DllImport("dwmapi.dll")]
    private static extern int DwmSetWindowAttribute(IntPtr window, int attribute, ref int value, int size);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool FlashWindowEx(ref FlashInfo info);

    private static ITaskbarList3 taskbar;
    private static bool taskbarMissing;

    public static void SetTheme(IntPtr window, Palette palette)
    {
        int dark = palette.Dark ? 1 : 0;
        if (DwmSetWindowAttribute(window, 20, ref dark, sizeof(int)) != 0)
            DwmSetWindowAttribute(window, 19, ref dark, sizeof(int));
        // Windows 11 paints the title bar in the page colour; older systems ignore it.
        int caption = palette.Background.R | palette.Background.G << 8 | palette.Background.B << 16;
        DwmSetWindowAttribute(window, 35, ref caption, sizeof(int));
    }

    // "42" shows 42 %, "error" a red bar, anything else clears it.
    public static void SetProgress(IntPtr window, string state)
    {
        ITaskbarList3 list = Taskbar();
        if (list == null) return;
        try
        {
            if (state == "error")
            {
                list.SetProgressState(window, 4);
                list.SetProgressValue(window, 100, 100);
            }
            else if (int.TryParse(state, out int percent))
            {
                list.SetProgressState(window, 2);
                list.SetProgressValue(window, (ulong)Math.Max(1, Math.Min(100, percent)), 100);
            }
            else list.SetProgressState(window, 0);
        }
        catch (COMException) { }
    }

    public static void Flash(IntPtr window)
    {
        // FLASHW_TRAY | FLASHW_TIMERNOFG: blink the taskbar button until the window is opened.
        var info = new FlashInfo { Size = (uint)Marshal.SizeOf(typeof(FlashInfo)), Window = window, Flags = 2 | 12 };
        FlashWindowEx(ref info);
    }

    private static ITaskbarList3 Taskbar()
    {
        if (taskbar != null || taskbarMissing) return taskbar;
        try
        {
            taskbar = (ITaskbarList3)new TaskbarList();
            taskbar.HrInit();
        }
        catch (Exception error) when (error is COMException || error is InvalidCastException)
        {
            taskbar = null;
            taskbarMissing = true;
        }
        return taskbar;
    }

    public static GraphicsPath Capsule(RectangleF bounds)
    {
        var path = new GraphicsPath();
        float diameter = Math.Min(bounds.Height, bounds.Width);
        if (diameter <= 0) return path;
        path.AddArc(bounds.Left, bounds.Top, diameter, diameter, 90, 180);
        path.AddArc(bounds.Right - diameter, bounds.Top, diameter, diameter, 270, 180);
        path.CloseFigure();
        return path;
    }
}

// A rounded button in the style of the page: ink for the main action,
// an outline for the others.
internal sealed class PillButton : Control
{
    private bool hover, pressed;
    private Palette palette = Palette.For(true);

    public PillButton(bool primary)
    {
        Primary = primary;
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint
            | ControlStyles.ResizeRedraw | ControlStyles.Selectable | ControlStyles.StandardClick, true);
        Font = new Font("Segoe UI Semibold", 9.75f);
        Height = 40;
        Margin = new Padding(4, 0, 4, 0);
        Cursor = Cursors.Hand;
        TabStop = true;
        AccessibleRole = AccessibleRole.PushButton;
    }

    public bool Primary { get; }

    public Palette Palette
    {
        get => palette;
        set { palette = value; Invalidate(); }
    }

    protected override void OnTextChanged(EventArgs e)
    {
        base.OnTextChanged(e);
        Width = TextRenderer.MeasureText(Text, Font).Width + 44;
        AccessibleName = Text;
        Invalidate();
    }

    protected override void OnMouseEnter(EventArgs e) { hover = true; Invalidate(); base.OnMouseEnter(e); }
    protected override void OnMouseLeave(EventArgs e) { hover = pressed = false; Invalidate(); base.OnMouseLeave(e); }
    protected override void OnGotFocus(EventArgs e) { Invalidate(); base.OnGotFocus(e); }
    protected override void OnLostFocus(EventArgs e) { Invalidate(); base.OnLostFocus(e); }

    protected override void OnMouseDown(MouseEventArgs e)
    {
        if (e.Button == MouseButtons.Left) { pressed = true; Focus(); Invalidate(); }
        base.OnMouseDown(e);
    }

    protected override void OnMouseUp(MouseEventArgs e)
    {
        pressed = false;
        Invalidate();
        base.OnMouseUp(e);
    }

    protected override bool IsInputKey(Keys key) => key == Keys.Enter || key == Keys.Space || base.IsInputKey(key);

    protected override void OnKeyDown(KeyEventArgs e)
    {
        if (e.KeyCode == Keys.Enter || e.KeyCode == Keys.Space)
        {
            e.Handled = true;
            OnClick(EventArgs.Empty);
        }
        base.OnKeyDown(e);
    }

    private static Color Mix(Color a, Color b, float amount) => Color.FromArgb(
        (int)(a.R + (b.R - a.R) * amount), (int)(a.G + (b.G - a.G) * amount), (int)(a.B + (b.B - a.B) * amount));

    protected override void OnPaint(PaintEventArgs e)
    {
        Graphics graphics = e.Graphics;
        graphics.Clear(palette.Background);
        graphics.SmoothingMode = SmoothingMode.AntiAlias;
        Color fill = Primary ? palette.Ink : hover ? palette.Hover : palette.Background;
        if (Primary && (hover || pressed)) fill = Mix(fill, palette.Background, pressed ? .3f : .14f);
        using (GraphicsPath path = WindowChrome.Capsule(new RectangleF(.5f, .5f, Width - 1.5f, Height - 1.5f)))
        {
            using (var brush = new SolidBrush(fill)) graphics.FillPath(brush, path);
            if (!Primary) using (var pen = new Pen(palette.Line)) graphics.DrawPath(pen, path);
            if (Focused && ShowFocusCues) using (var pen = new Pen(palette.Text, 2)) graphics.DrawPath(pen, path);
        }
        TextRenderer.DrawText(graphics, Text, Font, ClientRectangle, Primary ? palette.InkText : palette.Text, fill,
            TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.SingleLine);
    }
}

internal sealed class StartupProgress : Control
{
    private readonly Timer timer = new Timer { Interval = 30 };
    private ProgressBarStyle style = ProgressBarStyle.Marquee;
    private Palette palette = Palette.For(true);
    private int progress;
    private float phase;

    public StartupProgress()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint
            | ControlStyles.ResizeRedraw, true);
        TabStop = false;
        AccessibleRole = AccessibleRole.ProgressBar;
        timer.Tick += (_, __) => { if (Visible && style == ProgressBarStyle.Marquee) { phase = (phase + 0.012f) % 1f; Invalidate(); } };
        timer.Start();
    }

    public Palette Palette
    {
        get => palette;
        set { palette = value; Invalidate(); }
    }

    public ProgressBarStyle Style
    {
        get => style;
        set { style = value; Invalidate(); }
    }

    public int Value
    {
        get => progress;
        set { progress = Math.Max(0, Math.Min(100, value)); Invalidate(); }
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        Graphics graphics = e.Graphics;
        graphics.Clear(palette.Background);
        if (Width <= 0 || Height <= 0) return;
        graphics.SmoothingMode = SmoothingMode.AntiAlias;
        var track = new RectangleF(0, 0, Width - 1, Height - 1);
        using (GraphicsPath path = WindowChrome.Capsule(track))
        using (var brush = new SolidBrush(palette.Track))
            graphics.FillPath(brush, path);
        float width = style == ProgressBarStyle.Marquee ? track.Width * .3f : track.Width * progress / 100f;
        float left = style == ProgressBarStyle.Marquee ? (track.Width + width) * phase - width : 0;
        var fill = RectangleF.Intersect(new RectangleF(left, 0, width, track.Height), track);
        if (fill.Width < 1) return;
        // The brand gradient of the app icon, as in the studio while Apollo works.
        using (GraphicsPath path = WindowChrome.Capsule(fill))
        using (var brush = new LinearGradientBrush(new RectangleF(0, 0, Math.Max(1, track.Width), track.Height),
            Color.FromArgb(34, 211, 238), Color.FromArgb(224, 64, 251), 0f))
        {
            brush.InterpolationColors = new ColorBlend {
                Colors = new[] { Color.FromArgb(34, 211, 238), Color.FromArgb(59, 130, 246), Color.FromArgb(139, 92, 246), Color.FromArgb(224, 64, 251) },
                Positions = new[] { 0f, .35f, .7f, 1f },
            };
            graphics.FillPath(brush, path);
        }
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing) timer.Dispose();
        base.Dispose(disposing);
    }
}
