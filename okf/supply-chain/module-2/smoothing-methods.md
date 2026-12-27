---
type: Concept
title: "Moving average and exponential smoothing"
description: "A moving average uses the mean of the last few periods."
tags: [supply-chain, module-2]
lecture: "2.2"
timestamp: 2026-12-28
---

# Moving average and exponential smoothing

A moving average uses the mean of the last few periods. Exponential smoothing adds part of the last error to the last forecast: F(t) = F(t-1) + a x (A(t-1) - F(t-1)). A higher a reacts faster but is noisier. Neither handles a season by itself, so see [Trend and seasonality](seasonality.md).

Covered in lecture 2.2.
