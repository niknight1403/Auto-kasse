package com.cartpulse.gate;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

public final class Checkout {
    public record Line(String name, long cents, int grams, int quantity, boolean restricted) {
        public Line {
            if (name == null || name.isBlank() || cents < 0 || cents > 100_000_000L || grams < 0 || grams > 100_000 || quantity < 1 || quantity > 999)
                throw new IllegalArgumentException("Ungültiger Artikel");
        }
    }
    public enum Gate { EMPTY, PAYMENT_OPEN, WEIGHT_MISMATCH, INSPECTION_REQUIRED, TEST_ALLOWED }
    private final List<Line> lines = new ArrayList<>();
    private boolean testPaid, inspected;
    public List<Line> lines() { return Collections.unmodifiableList(new ArrayList<>(lines)); }
    public void add(Line line) { if (lines.size() >= 500) throw new IllegalStateException("Warenkorb voll"); lines.add(java.util.Objects.requireNonNull(line)); invalidate(); }
    public void remove(int index) { lines.remove(index); invalidate(); }
    public void clear() { lines.clear(); invalidate(); }
    private void invalidate() { testPaid = false; inspected = false; }
    public long totalCents() { long n=0; for (Line l:lines) n=Math.addExact(n,Math.multiplyExact(l.cents(),l.quantity())); return n; }
    public long expectedGrams() { long n=0; for (Line l:lines) n=Math.addExact(n,Math.multiplyExact((long)l.grams(),l.quantity())); return n; }
    public void markTestPaid() { if (lines.isEmpty()) throw new IllegalStateException("Warenkorb leer"); testPaid=true; }
    public void markTestInspected() { if (!testPaid) throw new IllegalStateException("Testzahlung fehlt"); inspected=true; }
    public Gate gate(long measuredGrams, int toleranceGrams) {
        if (measuredGrams < 0 || toleranceGrams < 0 || toleranceGrams > 500) throw new IllegalArgumentException("Ungültiges Gewicht/Toleranz");
        if (lines.isEmpty()) return Gate.EMPTY;
        if (!testPaid) return Gate.PAYMENT_OPEN;
        if (Math.abs(measuredGrams-expectedGrams()) > toleranceGrams) return Gate.WEIGHT_MISMATCH;
        if (!inspected && lines.stream().anyMatch(Line::restricted)) return Gate.INSPECTION_REQUIRED;
        return Gate.TEST_ALLOWED;
    }
}
