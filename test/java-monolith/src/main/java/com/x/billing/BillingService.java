package com.x.billing;

import org.springframework.stereotype.Service;

@Service
public class BillingService {
    public String charge(String order) {
        // charge the customer for the order
        return "charged";
    }
}