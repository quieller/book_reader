using System;
using System.IO;
using System.Reflection;
using System.Drawing;
using System.Windows.Forms;
using System.Threading.Tasks;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: AssemblyTitle("Folio")]
[assembly: AssemblyVersion("1.2.0.0")]

static class Program {
    internal static byte[] Resource(string name) {
        using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream(name))
        using (var buffer = new MemoryStream()) {
            stream.CopyTo(buffer);
            return buffer.ToArray();
        }
    }

    [STAThread]
    public static int Main(string[] args) {
        AppDomain.CurrentDomain.AssemblyResolve += delegate(object sender, ResolveEventArgs ev) {
            string name = new AssemblyName(ev.Name).Name;
            if (name == "Microsoft.Web.WebView2.Core" || name == "Microsoft.Web.WebView2.WinForms")
                return Assembly.Load(Resource(name + ".dll"));
            return null;
        };
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        bool check = args.Length == 1 && args[0] == "--self-test";
        var form = new Shelf(check);
        Application.Run(form);
        return form.Status;
    }
}

sealed class Shelf : Form {
    const string Home = "https://folio.invalid/index.html";
    readonly bool checking;
    readonly WebView2 browser = new WebView2();
    public int Status { get; private set; }

    public Shelf(bool check) {
        checking = check;
        Status = check ? 1 : 0;
        Text = "Folio";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        BackColor = Color.FromArgb(16,27,28);
        StartPosition = FormStartPosition.CenterScreen;
        Size = new Size(1250,900);
        MinimumSize = new Size(460,520);
        if (check) { Opacity = 0; ShowInTaskbar = false; }
        browser.DefaultBackgroundColor = BackColor;
        browser.Dock = DockStyle.Fill;
        Controls.Add(browser);
    }

    protected override async void OnShown(EventArgs e) {
        base.OnShown(e);
        try {
            string root = checking ? Path.Combine(Path.GetTempPath(),"Folio-Test-"+Guid.NewGuid())
                : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"FolioBlood");
            string loader = Path.Combine(root,"sdk-1.0.3405.78");
            Directory.CreateDirectory(loader);
            string dll = Path.Combine(loader,"WebView2Loader.dll");
            if (!File.Exists(dll)) {
                var temp = dll + Guid.NewGuid();
                File.WriteAllBytes(temp,Program.Resource("WebView2Loader.dll"));
                try { File.Move(temp,dll); }
                catch (IOException) { if (!File.Exists(dll)) throw; File.Delete(temp); }
            }
            CoreWebView2Environment.SetLoaderDllFolderPath(loader);
            var env = await CoreWebView2Environment.CreateAsync(null,Path.Combine(root,"Profile"));
            await browser.EnsureCoreWebView2Async(env);
            var web = browser.CoreWebView2;
            web.Settings.AreDevToolsEnabled = false;
            web.Settings.IsWebMessageEnabled = false;
            web.Settings.AreHostObjectsAllowed = false;
            web.Settings.IsStatusBarEnabled = false;
            web.NewWindowRequested += (s,a) => a.Handled = true;
            web.NavigationStarting += (s,a) => { if (a.Uri != Home) a.Cancel = true; };
            web.AddWebResourceRequestedFilter("https://folio.invalid/*",CoreWebView2WebResourceContext.All);
            web.WebResourceRequested += (s,a) => {
                if (a.Request.Uri == Home)
                    a.Response = env.CreateWebResourceResponse(new MemoryStream(Program.Resource("Folio.html")),200,"OK","Content-Type: text/html; charset=utf-8\r\nCache-Control: no-store");
                else a.Response = env.CreateWebResourceResponse(null,404,"Not Found","");
            };
            web.DocumentTitleChanged += (s,a) => Text = web.DocumentTitle;
            web.Navigate(Home);
            if (checking) {
                await WaitFor("!!document.querySelector('.first button') && !document.querySelector('.poster')");
                await web.ExecuteScriptAsync("document.querySelector('header button[title]').click()");
                await WaitFor("document.documentElement.classList.contains('light')");
                await web.ExecuteScriptAsync("document.querySelector('header button[title]').click()");
                await WaitFor("!document.documentElement.classList.contains('light')");
                Status = 0;
                Close();
            }
        } catch (Exception ex) {
            Status = 1;
            if (checking) Console.Error.WriteLine(ex);
            else MessageBox.Show("Folio needs the Microsoft Edge WebView2 Runtime.\n\n"+ex.Message,"Folio");
            Close();
        }
    }

    async Task WaitFor(string expression) {
        for (int i=0; i<200; i++) {
            await Task.Delay(150);
            if (await browser.CoreWebView2.ExecuteScriptAsync(expression) == "true") return;
        }
        throw new TimeoutException(expression);
    }
}
