package com.cartpulse.gate;
public final class CheckoutTest {
    static void expect(boolean b) { if (!b) throw new AssertionError(); }
    static void fails(Runnable r) { try {r.run();} catch (IllegalArgumentException|IllegalStateException e) {return;} throw new AssertionError("Expected rejection"); }
    public static void main(String[] args) {
        Checkout c=new Checkout();
        expect(c.gate(0,0)==Checkout.Gate.EMPTY); fails(c::markTestPaid);
        c.add(new Checkout.Line("Apfel",199,200,3,false));
        expect(c.totalCents()==597 && c.expectedGrams()==600);
        expect(c.gate(600,50)==Checkout.Gate.PAYMENT_OPEN); fails(c::markTestInspected);
        c.markTestPaid(); expect(c.gate(650,50)==Checkout.Gate.TEST_ALLOWED);
        expect(c.gate(651,50)==Checkout.Gate.WEIGHT_MISMATCH);
        c.add(new Checkout.Line("Prüfartikel",999,100,1,true));
        expect(c.gate(700,0)==Checkout.Gate.PAYMENT_OPEN);
        c.markTestPaid(); expect(c.gate(700,0)==Checkout.Gate.INSPECTION_REQUIRED);
        c.markTestInspected(); expect(c.gate(700,0)==Checkout.Gate.TEST_ALLOWED);
        c.remove(1); expect(c.gate(600,0)==Checkout.Gate.PAYMENT_OPEN);
        fails(()->c.gate(-1,0)); fails(()->c.gate(0,501));
        fails(()->new Checkout.Line("",1,1,1,false)); fails(()->new Checkout.Line("X",-1,1,1,false));
        fails(()->new Checkout.Line("X",1,1,0,false));
        c.clear(); expect(c.totalCents()==0 && c.lines().isEmpty());
        System.out.println("CheckoutTest: all assertions passed");
    }
}
