package com.cartpulse.gate;

import android.os.SystemClock;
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
public final class SwarmPilotTest {
    private static final String TOKEN = "android-ci-swarm-only-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx";

    private WebView findWeb(View view) {
        if (view instanceof WebView) return (WebView) view;
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) view;
            for (int i=0; i<group.getChildCount(); i++) {
                WebView web = findWeb(group.getChildAt(i));
                if (web != null) return web;
            }
        }
        return null;
    }

    private String evaluate(ActivityScenario<PilotActivity> scenario, String js) throws Exception {
        CountDownLatch done = new CountDownLatch(1);
        AtomicReference<String> result = new AtomicReference<>();
        scenario.onActivity(activity -> {
            WebView web = findWeb(activity.getWindow().getDecorView());
            assertNotNull(web);
            web.evaluateJavascript(js, value -> { result.set(value); done.countDown(); });
        });
        assertTrue("WebView response timeout", done.await(5, TimeUnit.SECONDS));
        return result.get();
    }

    private void waitFor(ActivityScenario<PilotActivity> scenario, String js) throws Exception {
        long end = SystemClock.elapsedRealtime() + 20000;
        while (SystemClock.elapsedRealtime() < end) {
            if ("true".equals(evaluate(scenario, js))) return;
            SystemClock.sleep(200);
        }
        fail("Timed out waiting for Swarm UI condition: " + js);
    }

    private void click(ActivityScenario<PilotActivity> scenario, String id) throws Exception {
        waitFor(scenario, "!!document.getElementById('" + id + "')&&!document.getElementById('" + id + "').disabled");
        evaluate(scenario, "document.getElementById('" + id + "').click()");
    }

    private void state(ActivityScenario<PilotActivity> scenario, String expected) throws Exception {
        waitFor(scenario, "document.getElementById('swarm-status').textContent.startsWith('" + expected + " |')");
    }

    @Test public void actualLocalSwarmStartPauseResumeStop() throws Exception {
        try (ActivityScenario<PilotActivity> scenario = ActivityScenario.launch(PilotActivity.class)) {
            waitFor(scenario, "!!document.getElementById('swarm-token') && !!document.getElementById('swarm-start')");
            evaluate(scenario, "document.getElementById('swarm-token').value='" + TOKEN + "'");
            click(scenario, "swarm-refresh");
            waitFor(scenario, "document.getElementById('swarm-runtime').textContent.includes('Kein Worker gemeldet')");
            click(scenario, "swarm-start");
            state(scenario, "RUNNING");
            waitFor(scenario, "document.getElementById('swarm-status').textContent.includes('0/100')&&document.querySelectorAll('#swarm-roles p').length===10");
            waitFor(scenario, "!!document.getElementById('swarm-memory')&&document.getElementById('swarm-memory').textContent.includes('Noch keine Nachweise')");
            click(scenario, "swarm-pause");
            state(scenario, "PAUSED");
            click(scenario, "swarm-resume");
            state(scenario, "RUNNING");
            click(scenario, "swarm-stop");
            state(scenario, "STOPPED");
            click(scenario, "swarm-refresh");
            state(scenario, "STOPPED");
            waitFor(scenario, "document.getElementById('swarm-status').textContent.includes('verifiziert: 0')");
        }
    }
}
