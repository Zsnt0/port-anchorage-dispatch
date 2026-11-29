# Automated Port Anchorage Dispatch System

A Python simulator that decides which waiting ship gets the next free berth. It benchmarks **3 data structures × 2 scheduling algorithms** on a fleet of **1,000 ships** and shows the results in a Tkinter dashboard.

> EE367 Data Structures & Algorithms · King Abdulaziz University · Spring 2026 · Team project (5 members)

![Results](docs/results.png)

## Key results

| Metric | FIFO | Priority dispatch |
|---|---|---|
| Critical-ship average wait | 714.7 min | **252.8 min (−65%)** |
| Critical ships served early | 21.5% | **59.0%** |

| Data structure (priority dispatch) | Comparisons | Memory shifts |
|---|---|---|
| Array (Python list) | 677,155 | 312,418 |
| Singly linked list | 677,155 | 0 |
| **Min-heap (`heapq`)** | **17,376 (~39× fewer)** | 0 |

**Takeaway:** priority dispatch cuts the wait for critical ships by almost two-thirds, and a heap makes it cheap. The same policy on a list or linked list costs ~39× more comparisons.

## How it works

- **Fleet generator:** a reproducible fleet of 1,000 ships with arrival times and priority levels (5 = critical, 1 = lowest).
- **Data structures:** `ArrayDS`, a custom `LinkedListDS` and `HeapDS`, all behind the same interface.
- **Algorithms:** `FIFOScheduling` (by arrival) and `PriorityExtraction` (most urgent first).
- **Simulation:** two berths serve up to two ships per service cycle.
- **KPI tracker:** CPU time, comparisons, memory shifts, critical-ship wait and throughput.
- **Dashboard:** KPI charts drawn with `tk.Canvas`, using only the standard library.

## Run

```bash
python port_dispatch.py
```

Python 3.10+ with Tkinter (included with standard Python on Windows and macOS). There are no external packages.

## Team

Meshal Alsulami · Abdulrahman Bahlas · Ahmed Alamoudi · Nawaf Alghamdi · Omar Abusabaah

We shared the work across all parts of the project.
