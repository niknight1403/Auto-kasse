package com.cartpulse.gate;

import android.app.Activity;
import android.content.pm.ApplicationInfo;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.ViewGroup;
import android.webkit.*;
import android.widget.*;
import java.io.ByteArrayInputStream;

/** Debug-only local pilot dashboard; no JavaScript bridge or production payments. */
public final class PilotActivity extends Activity {
    static final String BASE="http://127.0.0.1:8000";
    private WebView web;
    private TextView state;
    static boolean allowed(Uri uri){
        return uri!=null && "http".equals(uri.getScheme())
            && "127.0.0.1".equals(uri.getHost()) && uri.getPort()==8000
            && uri.getUserInfo()==null;
    }
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    @Override public void onCreate(Bundle saved){
        super.onCreate(saved);
        if((getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE)==0){
            finish();return;
        }
        getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE);
        LinearLayout root=new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(12),dp(40),dp(12),dp(20));
        root.setBackgroundColor(Color.rgb(13,23,35));
        setContentView(root);
        state=new TextView(this);state.setTextColor(Color.WHITE);
        state.setText("Lokaler Backend-Pilot · USB-Verbindung / adb reverse");
        root.addView(state);
        LinearLayout controls=new LinearLayout(this);
        Button back=new Button(this);back.setText("Offline-Modus");back.setOnClickListener(v->finish());
        Button retry=new Button(this);retry.setText("Neu verbinden");retry.setOnClickListener(v->load());
        controls.addView(back);controls.addView(retry);root.addView(controls);
        web=new WebView(this);
        root.addView(web,new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,0,1));
        WebSettings settings=web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(false);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        settings.setSupportMultipleWindows(false);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        CookieManager.getInstance().setAcceptCookie(false);
        web.setWebChromeClient(new WebChromeClient());
        web.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView view,WebResourceRequest req){
                return !allowed(req.getUrl());
            }
            @Override public boolean shouldOverrideUrlLoading(WebView view,String url){
                return !allowed(Uri.parse(url));
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView view,WebResourceRequest req){
                if(allowed(req.getUrl())) return null;
                return new WebResourceResponse("text/plain","UTF-8",403,"Blocked",
                    java.util.Collections.emptyMap(),new ByteArrayInputStream(new byte[0]));
            }
            @Override public void onReceivedError(WebView view,WebResourceRequest req,WebResourceError error){
                if(req.isForMainFrame()) state.setText("Backend nicht erreichbar. Starte den lokalen Server und adb reverse.");
            }
        });
        load();
    }
    private void load(){
        if(web==null)return;
        state.setText("Lokaler Backend-Pilot · keine echten Zahlungen");
        web.loadUrl(BASE+"/");
    }
    @Override protected void onDestroy(){
        if(web!=null){web.stopLoading();web.clearHistory();web.clearCache(true);
            if(web.getParent() instanceof ViewGroup)((ViewGroup)web.getParent()).removeView(web);
            web.destroy();web=null;}
        super.onDestroy();
    }
}
