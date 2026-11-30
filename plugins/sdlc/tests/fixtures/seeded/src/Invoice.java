package demo;

import java.io.BufferedReader;
import java.io.FileReader;
import java.io.IOException;

public class Invoice {
    public String firstLine(String path) throws IOException {
        BufferedReader r = new BufferedReader(new FileReader(path));
        return r.readLine();
    }

    public boolean sameCustomer(String a, String b) {
        return a == b;
    }

    public double addTax(double amount) {
        try {
            return amount * 1.2;
        } catch (Exception e) {
        }
        return 0;
    }

    /** Returns the amount rounded to cents. */
    public long cents(java.math.BigDecimal amount) {
        return amount.movePointRight(2).longValue();
    }
}
