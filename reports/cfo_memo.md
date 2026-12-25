# CFO Decision Memo – Zippto Night Owl

**Date:** 26 December 2026  
**Subject:** Night delivery performance and free-delivery experiment  
**Period covered:** 28 September – 23 November 2026

## Executive Summary

The Night Owl service is attracting customers, and the free-delivery experiment shows that customers tend to place more orders when delivery is free. However, higher order volumes have not translated into higher profitability.

During the analysis period, the service completed 29,343 night orders and generated approximately ₹1.39 crore in GMV. Despite positive contribution from individual orders before fixed store expenses, the overall night operation recorded a loss of approximately ₹6.68 lakh.

Based on these results, I would recommend improving the current operating model before expanding the service.

## 1. How is the night business performing?

The overall numbers show that the night service is generating business, but the operating costs are still too high.

| Metric | Result |
|---|---:|
| Delivered night orders | 29,343 |
| Night GMV | ₹1.39 Cr |
| Variable contribution | ₹14.29 lakh |
| Night-store operating costs | ₹20.98 lakh |
| Final contribution | **-₹6.68 lakh** |
| Contribution per order | **-₹22.78** |

The main concern is that the contribution earned from orders is not enough to cover the cost of keeping stores operational throughout the night.

### Performance across cities

There are also noticeable differences between cities.

| City | Contribution per order |
|---|---:|
| Hyderabad | -₹53.96 |
| Gurugram | -₹52.41 |
| Mumbai | -₹10.43 |
| Bengaluru | -₹2.68 |

Hyderabad and Gurugram are currently the biggest concerns. Bengaluru is performing relatively better and is much closer to breaking even.

I would start by understanding why operating costs are so high in Hyderabad and Gurugram rather than making changes across all four cities at once.

## 2. Did free delivery help?

We tested free delivery with 42,000 customers, divided into a control group and a free-delivery group.

| Metric | Control | Free delivery |
|---|---:|---:|
| Assigned customers | 20,902 | 21,098 |
| Night conversion rate | 21.18% | 21.53% |
| Night orders per customer | 0.6501 | 0.7467 |
| Average order value | ₹474.34 | ₹473.89 |
| Contribution per customer | ₹40.30 | ₹27.82 |

The results are interesting.

Customers receiving free delivery placed approximately 14.86% more night orders per assigned customer. This increase was statistically significant.

However, the conversion-rate improvement was not statistically significant, and average order value remained almost unchanged.

More importantly, contribution per customer fell by approximately ₹12.48 in the free-delivery group.

This suggests that free delivery encouraged customers to order more frequently, but the additional orders came at a financial cost.

I would not recommend offering free delivery to every night-time customer based on these results.

## 3. Will the free-delivery effect continue?

The weekly results show that the initial impact of free delivery did not last at the same level throughout the experiment.

The difference between the two groups started at approximately 36.52% in the first week and gradually declined to almost zero by the eighth week.

The statistical trend analysis also found a significant decline in the treatment effect over time.

This is a possible sign of a novelty effect. Customers may have responded more positively when the offer was first introduced, but the benefit became smaller over time.

We should be careful not to assume novelty is the only explanation. Further experiments would help us understand what caused the decline.

## 4. What should we do next?

Based on the findings, I would focus on five areas:

1. **Review city-level costs:** Start with Hyderabad and Gurugram to understand rider expenses, store utilisation and night operating costs.

2. **Avoid blanket free delivery:** Instead of offering free delivery to everyone, test targeted offers for customers who are more likely to respond profitably.

3. **Improve store utilisation:** Review whether every night-enabled store needs to operate throughout the entire night. Any change should consider customer demand and service commitments.

4. **Measure profitability, not just orders:** Future campaigns should be judged by their contribution per assigned customer and fully loaded contribution, not simply by the increase in order volume.

5. **Test before expanding:** Run smaller experiments with different delivery-fee offers and customer segments before investing in additional night operations.

## Final Recommendation

The Night Owl service has demonstrated customer demand, but its current cost structure makes it difficult to operate profitably.

Free delivery helped increase ordering frequency, but it also reduced contribution per customer. Expanding the same offer without addressing this issue could increase losses rather than improve the business.

My recommendation is to retain the opportunity, focus on reducing operating costs and test more targeted promotions before considering further expansion.

**Final decision: Optimise the existing night operation before scaling it.**

*Source: Analysis of supplied Zippto datasets, SQL business queries, customer experiment results and Streamlit dashboard. Financial calculations use the provided unit-economics assumptions.*