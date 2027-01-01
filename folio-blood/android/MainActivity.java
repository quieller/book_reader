package app.folio.blood;

import android.app.Activity;
import android.content.Intent;
import android.content.ClipData;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.WindowInsets;
import android.webkit.*;
import android.widget.FrameLayout;
import java.io.*;
import java.util.ArrayList;

public final class MainActivity extends Activity {
    private static final String HOME = "https://appassets.androidplatform.net/Folio.html";
    private WebView web;
    private ValueCallback<Uri[]> pending;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        FrameLayout frame = new FrameLayout(this);
        frame.setBackgroundColor(0xff101b1c);
        web = new WebView(this);
        web.setBackgroundColor(0xff101b1c);
        frame.addView(web);
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            frame.setOnApplyWindowInsetsListener((v,ins) -> {
                android.graphics.Insets i = ins.getInsets(WindowInsets.Type.systemBars() |
                    WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(i.left,i.top,i.right,i.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        setContentView(frame);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView w, WebResourceRequest req) {
                return true;
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView w, WebResourceRequest req) {
                if (HOME.equals(req.getUrl().toString())) {
                    try {
                        return new WebResourceResponse("text/html","UTF-8",getAssets().open("Folio.html"));
                    } catch (IOException ex) { throw new IllegalStateException(ex); }
                }
                return new WebResourceResponse("text/plain","UTF-8",new ByteArrayInputStream(new byte[0]));
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView w,ValueCallback<Uri[]> cb,FileChooserParams params) {
                if (pending != null) pending.onReceiveValue(null);
                pending = cb;
                Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("application/pdf")
                    .addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true);
                try { startActivityForResult(i,1); }
                catch (android.content.ActivityNotFoundException e) { pending=null; cb.onReceiveValue(null); }
                return true;
            }
        });
        if (Build.VERSION.SDK_INT >= 33)
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(0,this::back);
        web.loadUrl(HOME);
    }
    @Override protected void onActivityResult(int code,int result,Intent data) {
        super.onActivityResult(code,result,data);
        if (code!=1 || pending==null) return;
        ArrayList<Uri> files = new ArrayList<>();
        if (result==RESULT_OK && data!=null) {
            ClipData clip = data.getClipData();
            if (clip!=null) {
                for(int i=0;i<clip.getItemCount();i++) add(files,clip.getItemAt(i).getUri());
            } else add(files,data.getData());
        }
        pending.onReceiveValue(files.isEmpty()?null:files.toArray(new Uri[0]));
        pending=null;
    }
    private static void add(ArrayList<Uri> files,Uri uri) {
        if (uri!=null && "content".equals(uri.getScheme())) files.add(uri);
    }
    private void back() {
        web.evaluateJavascript("window.folioBack?.() || false",value -> {
            if (!"true".equals(value)) moveTaskToBack(true);
        });
    }
    @Override public void onBackPressed() { back(); }
    @Override protected void onPause() { web.evaluateJavascript("window.folioPause?.()",null); web.onPause(); super.onPause(); }
    @Override protected void onResume() { super.onResume(); web.onResume(); }
    @Override protected void onDestroy() {
        if (pending!=null) pending.onReceiveValue(null);
        web.destroy();
        super.onDestroy();
    }
}
