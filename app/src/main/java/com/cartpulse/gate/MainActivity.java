package com.cartpulse.gate;

import android.app.Activity;
import android.os.Bundle;
import android.graphics.Color;
import android.view.View;
import android.widget.*;
import android.text.InputType;
import java.text.NumberFormat;
import java.util.Locale;
import java.util.UUID;
import java.math.BigDecimal;

public final class MainActivity extends Activity {
    private final Checkout checkout = new Checkout();
    private LinearLayout root, items;
    private TextView total, status, history;
    private EditText name, price, grams, quantity, measured;
    private CheckBox restricted;
    private final NumberFormat euro=NumberFormat.getCurrencyInstance(Locale.GERMANY);
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    private String money(long cents){return euro.format(BigDecimal.valueOf(cents,2));}
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        ScrollView scroll=new ScrollView(this);
        scroll.setFillViewport(true);
        root=new LinearLayout(this); root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(20),dp(48),dp(20),dp(48));root.setBackgroundColor(Color.rgb(13,23,35));
        scroll.addView(root);setContentView(scroll);
        text("CARTPULSE / AUTO-KASSE",24,0xff75e4c4);
        text("TESTMODUS · Keine echte Zahlung oder Schrankensteuerung",16,0xffffd18a);
        if((getApplicationInfo().flags & android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE)!=0){
            button("Backend-Pilot öffnen",()->startActivity(new android.content.Intent(this,PilotActivity.class)));
        }
        text("Artikel erfassen · Offline-Pilot",20,Color.WHITE);
        name=input("Artikelname",InputType.TYPE_CLASS_TEXT);
        price=input("Preis in Cent",InputType.TYPE_CLASS_NUMBER);
        grams=input("Einzelgewicht in Gramm",InputType.TYPE_CLASS_NUMBER);
        quantity=input("Menge",InputType.TYPE_CLASS_NUMBER);quantity.setText("1");
        restricted=new CheckBox(this);restricted.setText("Artikel erfordert manuelle Prüfung");restricted.setTextColor(Color.WHITE);root.addView(restricted);
        button("Artikel hinzufügen",()->{
            checkout.add(new Checkout.Line(name.getText().toString().trim(),number(price),Math.toIntExact(number(grams)),Math.toIntExact(number(quantity)),restricted.isChecked()));
            name.setText("");price.setText("");grams.setText("");quantity.setText("1");restricted.setChecked(false);refresh();
        });
        text("Warenkorb",20,Color.WHITE);
        items=new LinearLayout(this);items.setOrientation(LinearLayout.VERTICAL);root.addView(items);
        total=text("",20,0xff75e4c4);
        button("Warenkorb leeren",()->{checkout.clear();refresh();});
        text("Gate-Prüfung · Simulation",20,Color.WHITE);
        measured=input("Gemessenes Testgewicht in Gramm",InputType.TYPE_CLASS_NUMBER);
        status=text("Noch nicht geprüft",16,Color.WHITE);
        button("Testzahlung markieren",()->{checkout.markTestPaid();status.setText("Testzahlung markiert – kein Geldtransfer");});
        button("Manuelle Testprüfung markieren",()->{checkout.markTestInspected();status.setText("Testprüfung markiert");});
        button("Gate-Entscheidung prüfen (50 g)",()->status.setText(gateLabel(checkout.gate(number(measured),50))));
        button("Testvorgang lokal abschließen",()->{
            if(checkout.gate(number(measured),50)!=Checkout.Gate.TEST_ALLOWED)throw new IllegalStateException("Testvorgang nicht freigegeben");
            android.content.SharedPreferences prefs=getSharedPreferences("test_journal",MODE_PRIVATE);
            String entry=UUID.randomUUID()+" | "+new java.util.Date()+" | "+money(checkout.totalCents())+" | TEST";
            String old=prefs.getString("entries","");
            String combined=entry+"\n"+old;
            if(combined.length()>40000)combined=combined.substring(0,40000);
            if(!prefs.edit().putString("entries",combined).commit())throw new IllegalStateException("Journal konnte nicht gespeichert werden");
            checkout.clear();refresh();history.setText(combined);
            status.setText("Testvorgang gespeichert. Keine physische Freigabe.");
        });
        text("Lokales Testjournal",20,Color.WHITE);
        history=text(getSharedPreferences("test_journal",MODE_PRIVATE).getString("entries","Noch keine Testvorgänge"),14,0xffd5e0ea);
        refresh();
    }
    private String gateLabel(Checkout.Gate gate){
        switch(gate){
            case EMPTY:return "Warenkorb leer";
            case PAYMENT_OPEN:return "Testzahlung offen";
            case WEIGHT_MISMATCH:return "Gewicht abweichend";
            case INSPECTION_REQUIRED:return "Manuelle Testprüfung erforderlich";
            case TEST_ALLOWED:return "Simulation: Freigabe möglich – kein Hardwarebefehl";
            default:throw new IllegalStateException("Unbekannter Zustand");
        }
    }
    private long number(EditText e){return Long.parseLong(e.getText().toString().trim());}
    private TextView text(String value,int size,int color){
        TextView t=new TextView(this);t.setText(value);t.setTextSize(size);t.setTextColor(color);t.setPadding(0,dp(9),0,dp(9));root.addView(t);return t;
    }
    private EditText input(String hint,int type){
        EditText e=new EditText(this);e.setHint(hint);e.setInputType(type);e.setSingleLine(true);e.setTextColor(Color.WHITE);e.setHintTextColor(0xffaebfce);root.addView(e);return e;
    }
    private void button(String label,Runnable task){
        Button b=new Button(this);b.setText(label);b.setAllCaps(false);b.setMinHeight(dp(48));root.addView(b);
        b.setOnClickListener(v->{try{task.run();}catch(RuntimeException ex){statusError(ex);}});
    }
    private void statusError(RuntimeException ex){
        String message=(ex instanceof NumberFormatException||ex instanceof ArithmeticException)?"Bitte gültige Zahlen eingeben":ex.getMessage();
        Toast.makeText(this,message==null?"Aktion nicht möglich":message,Toast.LENGTH_LONG).show();
    }
    private void refresh(){
        items.removeAllViews();
        java.util.List<Checkout.Line> list=checkout.lines();
        for(int i=0;i<list.size();i++){
            final int index=i;Checkout.Line l=list.get(i);
            Button row=new Button(this);row.setAllCaps(false);row.setText(l.quantity()+" × "+l.name()+" · "+money(l.cents()*l.quantity())+" · Entfernen");
            row.setOnClickListener(v->{checkout.remove(index);refresh();});items.addView(row);
        }
        total.setText("Summe: "+money(checkout.totalCents())+"  |  Soll: "+checkout.expectedGrams()+" g");
        status.setText("Warenkorb aktualisiert – Testfreigaben zurückgesetzt");
    }
}
