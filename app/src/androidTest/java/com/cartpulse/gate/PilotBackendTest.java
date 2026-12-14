package com.cartpulse.gate;

import android.net.Uri;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.WebView;
import androidx.test.core.app.ActivityScenario;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import org.junit.Test;
import org.junit.runner.RunWith;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;
import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public class PilotBackendTest {
    private static WebView findWeb(View view){
        if(view instanceof WebView)return (WebView)view;
        if(view instanceof ViewGroup){
            ViewGroup group=(ViewGroup)view;
            for(int i=0;i<group.getChildCount();i++){
                WebView web=findWeb(group.getChildAt(i));
                if(web!=null)return web;
            }
        }
        return null;
    }
    private static String eval(ActivityScenario<PilotActivity> scenario,String js) throws Exception {
        CountDownLatch done=new CountDownLatch(1);
        AtomicReference<String> result=new AtomicReference<>();
        scenario.onActivity(activity->{
            WebView web=findWeb(activity.getWindow().getDecorView());
            assertNotNull(web);
            web.evaluateJavascript(js,v->{result.set(v);done.countDown();});
        });
        assertTrue("WebView evaluation timed out",done.await(10,TimeUnit.SECONDS));
        return result.get();
    }
    private static void waitFor(ActivityScenario<PilotActivity> scenario,String expression) throws Exception {
        long until=System.nanoTime()+TimeUnit.SECONDS.toNanos(45);
        while(System.nanoTime()<until){
            if("true".equals(eval(scenario,"Boolean("+expression+")")))return;
            Thread.sleep(200);
        }
        fail("Expected WebView state: "+expression);
    }
    @Test public void restrictNavigation(){
        assertTrue(PilotActivity.allowed(Uri.parse("http://127.0.0.1:8000/api/health")));
        assertFalse(PilotActivity.allowed(Uri.parse("http://127.0.0.1:8001/")));
        assertFalse(PilotActivity.allowed(Uri.parse("http://127.0.0.1.evil.example:8000/")));
        assertFalse(PilotActivity.allowed(Uri.parse("file:///data/local/tmp/test")));
        assertFalse(PilotActivity.allowed(Uri.parse("http://user@127.0.0.1:8000/")));
        assertFalse(PilotActivity.allowed(Uri.parse("https://example.com/")));
    }
    @Test public void realBackendPilotFlow() throws Exception {
        try(ActivityScenario<PilotActivity> scenario=ActivityScenario.launch(PilotActivity.class)){
            waitFor(scenario,"document.getElementById('health-status')?.textContent.includes('Backend erreichbar')");
            eval(scenario,"document.getElementById('operator-token').value='android-ci-test-only-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx';document.querySelector('[data-s=normal]').click()");
            waitFor(scenario,"!document.getElementById('open-transaction').disabled && document.getElementById('checkout-total').textContent.includes('4,48')");
            eval(scenario,"document.getElementById('open-transaction').click()");
            waitFor(scenario,"document.getElementById('checkout-notice').textContent.includes('Zahlung nicht verfügbar')");
            eval(scenario,"document.getElementById('load-receipt').click()");
            waitFor(scenario,"document.getElementById('pilot-receipt').textContent.includes('KEIN ZAHLUNGSNACHWEIS') && document.getElementById('pilot-receipt').textContent.includes('4,48 EUR')");
            waitFor(scenario,"!document.getElementById('print-receipt').disabled");
            eval(scenario,"document.querySelector('[data-s=weight]').click()");
            waitFor(scenario,"document.getElementById('checkout-notice').textContent.includes('Mitarbeiterprüfung erforderlich') && document.getElementById('open-transaction').disabled");
        }
    }
}
