package com.x;
import javax.persistence.Entity;
import javax.persistence.Id;
import java.math.BigDecimal;
@Entity
public class Foo {
    @Id private Integer id;
    private BigDecimal amount;
    public Integer id() { return new Integer(id); }
    public BigDecimal roundDown() { return amount.setScale(2, BigDecimal.ROUND_DOWN); }
}
