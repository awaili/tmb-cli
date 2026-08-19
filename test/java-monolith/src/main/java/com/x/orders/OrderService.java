package com.x.orders;

import com.x.billing.BillingService;
import com.x.inventory.InventoryService;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class OrderService {
    private final BillingService billingService = new BillingService();
    private final InventoryService inventoryService = new InventoryService();

    @PostMapping("/orders")
    public String placeOrder(@RequestBody String order) {
        inventoryService.check(order);
        billingService.charge(order);
        return "ok";
    }
}