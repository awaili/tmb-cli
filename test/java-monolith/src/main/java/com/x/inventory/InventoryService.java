package com.x.inventory;

import org.springframework.stereotype.Service;

@Service
public class InventoryService {
    public boolean check(String order) {
        // reserve stock for the order
        return true;
    }
}