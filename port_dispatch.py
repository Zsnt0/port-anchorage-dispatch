"""
EE367 Data Structures and Algorithms Final Project
Team 1 - Automated Port Anchorage Dispatch System
EE367 Project Submission

Team Members:
    - Meshal Alsulami
    - Abdulrahman Bahlas
    - Ahmed Alamoudi
    - Nawaf Alghamdi
    - Omar Abusabaah
Project Overview:
    We built this program to compare six port-dispatch methods for
    assigning ships from an anchorage queue to two available berths. The
    comparison follows the EE367 project requirement of combining three
    data structures with two scheduling algorithms:

        3 data structures x 2 algorithms = 6 dispatch methods

Data Structures:
    1. ArrayDS       - Python list
    2. LinkedListDS  - custom singly linked list
    3. HeapDS        - min-heap using heapq

Algorithms:
    1. FIFOScheduling      - dispatch ships by arrival time
    2. PriorityExtraction  - dispatch the most urgent ship first

Simulation Notes:
    - Two berths can serve up to two ships in each service cycle.
    - Priority 5 represents the highest/critical priority; priority 1 is lowest.
    - KPI charts are drawn with tk.Canvas and standard-library modules only.

This file is intentionally kept as a single Python script so it can be run
and reviewed easily during the final project submission.
"""

import heapq
import random
import time
import tkinter as tk


# We experiment settings for the EE367 comparison.
# These constants keep the simulation repeatable during grading and demos.
SHIP_COUNT = 1000
SERVICE_TIME_MINUTES = 3
BERTH_COUNT = 2
CRITICAL_RATIO = 0.35
EARLY_WINDOW_RATIO = 0.20
RANDOM_SEED = 367

ANIMATION_SHIP_LIMIT = 20
ANIMATION_STEP_MS = 16
ANIMATION_FRAMES_PER_SHIP = 42


# Shared GUI palette for the Tkinter interface.
# The dispatch logic below does not depend on these colors.
COLORS = {
    "bg": "#071017",
    "panel": "#0c1822",
    "panel_alt": "#102231",
    "table": "#0a151e",
    "border": "#1f3b4b",
    "text": "#e9f7ff",
    "muted": "#8ba6b5",
    "cyan": "#00c8ff",
    "green": "#19f28a",
    "yellow": "#ffd166",
    "red": "#ff5c7a",
    "ocean_top": "#092536",
    "ocean_mid": "#06354c",
    "ocean_deep": "#031822",
    "dock": "#283945",
    "dock_edge": "#5c7180",
}


# Priority colors make urgent ships easier to follow in the animation.
PRIORITY_COLORS = {
    5: "#ff3b4f",  # Critical
    4: "#ff8c1a",
    3: "#ffd166",
    2: "#8cff9a",
    1: "#0f7d43",  # Lowest
}


# Core records used by every scheduling method in the comparison.
class Ship:
    def __init__(self, ship_id, urgency_score, arrival_time, arrival_order):
        self.ship_id = ship_id
        self.urgency_score = urgency_score
        self.arrival_time = arrival_time
        self.arrival_order = arrival_order
        self.wait_time = 0
        self.service_cycle = 0

    def is_critical(self):
        return self.urgency_score == 5

    def clone(self):
        return Ship(
            self.ship_id,
            self.urgency_score,
            self.arrival_time,
            self.arrival_order,
        )


class Node:
    def __init__(self, ship):
        self.ship = ship
        self.next = None


# KPITracker collects the measurements shown in the comparison matrix.
class KPITracker:
    def __init__(self):
        self.cpu_ms = 0.0
        self.memory_shifts = 0
        self.comparisons = 0
        self.critical_avg_wait = 0.0
        self.critical_throughput = 0.0

    def finalize_wait_kpis(self, dispatch_order):
        early_limit = int(len(dispatch_order) * EARLY_WINDOW_RATIO)
        critical_count = 0
        critical_wait_total = 0
        critical_in_early_window = 0

        for position, ship in enumerate(dispatch_order):
            service_cycle = position // BERTH_COUNT
            ship.service_cycle = service_cycle
            ship.wait_time = service_cycle * SERVICE_TIME_MINUTES
            if ship.is_critical():
                critical_count += 1
                critical_wait_total += ship.wait_time
                if position < early_limit:
                    critical_in_early_window += 1

        if critical_count > 0:
            self.critical_avg_wait = critical_wait_total / critical_count
            self.critical_throughput = (
                critical_in_early_window / critical_count
            ) * 100.0

    def display_values(self):
        return {
            "CPU Time": f"{self.cpu_ms:.3f} ms",
            "Memory Shifts": f"{self.memory_shifts:,}",
            "Comparisons": f"{self.comparisons:,}",
            "Critical Avg Wait": f"{self.critical_avg_wait:.1f} min",
            "Critical Throughput": f"{self.critical_throughput:.1f}%",
        }


class HeapRecord:
    def __init__(self, key, sequence, ship, metrics):
        self.key = key
        self.sequence = sequence
        self.ship = ship
        self.metrics = metrics

    def __lt__(self, other):
        for index in range(len(self.key)):
            self.metrics.comparisons += 1
            if self.key[index] != other.key[index]:
                return self.key[index] < other.key[index]

        self.metrics.comparisons += 1
        return self.sequence < other.sequence


# Data structure 1: array/list implementation.
class ArrayDS:
    # ArrayDS starts as a plain Python list; setup is constant time.
    def __init__(self):
        self._items = []
        self.shift_count = 0

    # Clear the list and shift counter before each fresh method run.
    def reset(self):
        self._items = []
        self.shift_count = 0

    # Appending is amortized O(1), which keeps fleet loading simple.
    def append(self, ship):
        self._items.append(ship)

    # FIFO on a list is costly because removing index 0 slides later ships left.
    def pop_front(self):
        if len(self._items) == 0:
            return None

        self.shift_count += len(self._items) - 1
        return self._items.pop(0)

    # Priority removal may come from the middle, so later ships shift one place left.
    def pop_at(self, index):
        if index < 0 or index >= len(self._items):
            return None

        self.shift_count += len(self._items) - index - 1
        return self._items.pop(index)

    # Direct index access is O(1) and supports the priority scan.
    def get(self, index):
        return self._items[index]

    # Return a shallow copy when a caller needs a snapshot of the stored ships.
    def to_list(self):
        return self._items[:]

    # len(ArrayDS) reports how many ships are still waiting.
    def __len__(self):
        return len(self._items)

    # This helper keeps the dispatch loop readable.
    def is_empty(self):
        return len(self._items) == 0


# Data structure 2: custom singly linked-list implementation.
class LinkedListDS:
    # LinkedListDS keeps head and tail pointers, plus a stored size.
    def __init__(self):
        self.head = None
        self.tail = None
        self._size = 0
        self.shift_count = 0

    # Reset all node references so the next method starts with an empty queue.
    def reset(self):
        self.head = None
        self.tail = None
        self._size = 0
        self.shift_count = 0

    # With a tail pointer, adding a ship stays O(1).
    def append(self, ship):
        new_node = Node(ship)

        if self.head is None:
            self.head = new_node
            self.tail = new_node
        else:
            self.tail.next = new_node
            self.tail = new_node

        self._size += 1

    # FIFO removal from the head is O(1) for the linked-list case.
    def remove_head(self):
        if self.head is None:
            return None

        removed_ship = self.head.ship
        self.head = self.head.next

        if self.head is None:
            self.tail = None

        self._size -= 1
        return removed_ship

    # When the previous node is already known, unlinking the target node is O(1).
    def remove_node(self, previous_node, target_node):
        if target_node is None:
            return None

        if previous_node is None:
            self.head = target_node.next
            if self.head is None:
                self.tail = None
        else:
            previous_node.next = target_node.next
            if target_node is self.tail:
                self.tail = previous_node

        self._size -= 1
        return target_node.ship

    # The stored size makes len(LinkedListDS) O(1).
    def __len__(self):
        return self._size

    # This helper gives the scheduler a clean empty-queue check.
    def is_empty(self):
        return self._size == 0


# Data structure 3: heap implementation using Python heapq.
class HeapDS:
    # HeapDS wraps heapq so both algorithms can share the same interface.
    def __init__(self):
        self._heap = []
        self.shift_count = 0

    # Reset the heap and counter before loading another method run.
    def reset(self):
        self._heap = []
        self.shift_count = 0

    # heapq pushes in O(log n), preserving the heap after every insert.
    def push(self, record):
        heapq.heappush(self._heap, record)

    # heappop removes the best keyed record in O(log n).
    def pop(self):
        if len(self._heap) == 0:
            return None
        return heapq.heappop(self._heap)

    # The heap size is available directly from the internal list.
    def __len__(self):
        return len(self._heap)

    # Empty checks stay consistent with the array and linked-list classes.
    def is_empty(self):
        return len(self._heap) == 0


# Algorithm 1: first-in, first-out scheduling.
class FIFOScheduling:
    # Load ships in arrival order; the heap version stores arrival time as its key.
    def prepare(self, data_structure, ships, metrics):
        data_structure.reset()

        for sequence, original_ship in enumerate(ships):
            ship = original_ship.clone()

            if isinstance(data_structure, HeapDS):
                heap_key = (ship.arrival_time,)
                data_structure.push(HeapRecord(heap_key, sequence, ship, metrics))
            else:
                data_structure.append(ship)

    # Extract one ship using FIFO behavior for the active data structure.
    def extract_next(self, data_structure, metrics):
        if isinstance(data_structure, ArrayDS):
            return data_structure.pop_front()

        if isinstance(data_structure, LinkedListDS):
            return data_structure.remove_head()

        if isinstance(data_structure, HeapDS):
            record = data_structure.pop()
            if record is None:
                return None
            return record.ship

        raise TypeError("Unsupported data structure for FIFO scheduling.")

    # Run FIFO in two-berth service cycles until every ship has been dispatched.
    def run(self, data_structure, ships, metrics):
        self.prepare(data_structure, ships, metrics)
        dispatch_order = []

        while not data_structure.is_empty():
            for _ in range(BERTH_COUNT):
                if data_structure.is_empty():
                    break
                dispatch_order.append(self.extract_next(data_structure, metrics))

        metrics.memory_shifts = data_structure.shift_count
        return dispatch_order


# Algorithm 2: priority-based extraction for urgent ships.
class PriorityExtraction:
    # Build the priority key used by the heap-based priority method.
    def priority_key(self, ship):
        # heapq returns the smallest key, so urgency is stored as negative to make Priority 5 leave first.
        return (-ship.urgency_score, ship.arrival_time)

    # Compare urgency first, then arrival time, then original order for stable ties.
    def is_more_urgent(self, candidate, current_best, metrics):
        metrics.comparisons += 1
        if candidate.urgency_score != current_best.urgency_score:
            return candidate.urgency_score > current_best.urgency_score

        metrics.comparisons += 1
        if candidate.arrival_time != current_best.arrival_time:
            return candidate.arrival_time < current_best.arrival_time

        metrics.comparisons += 1
        return candidate.arrival_order < current_best.arrival_order

    # Load ships for priority dispatch; heap records receive the priority key immediately.
    def prepare(self, data_structure, ships, metrics):
        data_structure.reset()

        for sequence, original_ship in enumerate(ships):
            ship = original_ship.clone()

            if isinstance(data_structure, HeapDS):
                data_structure.push(
                    HeapRecord(self.priority_key(ship), sequence, ship, metrics)
                )
            else:
                data_structure.append(ship)

    # Extract the most urgent ship according to the active data structure.
    def extract_next(self, data_structure, metrics):
        if isinstance(data_structure, ArrayDS):
            best_index = 0
            best_ship = data_structure.get(0)

            for index in range(1, len(data_structure)):
                candidate = data_structure.get(index)
                if self.is_more_urgent(candidate, best_ship, metrics):
                    best_index = index
                    best_ship = candidate

            return data_structure.pop_at(best_index)

        if isinstance(data_structure, LinkedListDS):
            best_previous = None
            best_node = data_structure.head
            previous = data_structure.head
            current = data_structure.head.next

            while current is not None:
                if self.is_more_urgent(current.ship, best_node.ship, metrics):
                    best_previous = previous
                    best_node = current

                previous = current
                current = current.next

            return data_structure.remove_node(best_previous, best_node)

        if isinstance(data_structure, HeapDS):
            record = data_structure.pop()
            if record is None:
                return None
            return record.ship

        raise TypeError("Unsupported data structure for priority extraction.")

    # Run priority dispatch in two-berth cycles until all ships are served.
    def run(self, data_structure, ships, metrics):
        self.prepare(data_structure, ships, metrics)
        dispatch_order = []

        while not data_structure.is_empty():
            for _ in range(BERTH_COUNT):
                if data_structure.is_empty():
                    break
                dispatch_order.append(self.extract_next(data_structure, metrics))

        metrics.memory_shifts = data_structure.shift_count
        return dispatch_order


# MethodChoice connects one data structure with one scheduling strategy.
class MethodChoice:
    def __init__(self, code, data_structure_name, algorithm_name, ds_class, strategy, accent):
        self.code = code
        self.data_structure_name = data_structure_name
        self.algorithm_name = algorithm_name
        self.ds_class = ds_class
        self.strategy = strategy
        self.accent = accent

    def button_text(self):
        return f"{self.code}\n{self.data_structure_name}\n{self.algorithm_name}"

    def short_name(self):
        return f"{self.code} {self.data_structure_name} {self.algorithm_name}"


# FleetFactory creates the 1,000-ship test set used in each comparison run.
class FleetFactory:
    def __init__(self):
        self.seed = RANDOM_SEED
        self.ships = []
        self.regenerate()

    def regenerate(self):
        rng = random.Random(self.seed)
        self.seed += 1
        self.ships = []

        for index in range(SHIP_COUNT):
            if rng.random() < CRITICAL_RATIO:
                urgency_score = 5
            else:
                urgency_score = rng.randint(1, 4)

            self.ships.append(
                Ship(
                    ship_id=f"SHIP-{index + 1:04d}",
                    urgency_score=urgency_score,
                    arrival_time=index,
                    arrival_order=index,
                )
            )

    def get_ships(self):
        return self.ships

    def critical_count(self):
        count = 0
        for ship in self.ships:
            if ship.is_critical():
                count += 1
        return count


# Tkinter application code: layout, animation, buttons, and chart drawing.
class PortDispatchApp:
    def __init__(self, root):
        self.root = root
        self.root.title("EE367 Automated Port Anchorage Dispatch System")
        self.root.geometry("1360x820")
        self.root.minsize(1060, 640)
        self.root.configure(bg=COLORS["bg"])

        self.fleet_factory = FleetFactory()
        self.fifo_strategy = FIFOScheduling()
        self.priority_strategy = PriorityExtraction()

        self.methods = self.build_methods()
        self.method_by_code = {}
        for method in self.methods:
            self.method_by_code[method.code] = method

        self.result_vars = {}
        self.results = {}
        self.method_buttons = {}
        self.chart_canvases = {}

        self.animation_order = []
        self.animation_method = None
        self.animation_cycle_index = 0
        self.animation_frame = 0
        self.after_id = None
        self.is_paused = False

        self.status_var = tk.StringVar()
        self.status_var.set("Ready: select any of the six dispatch methods.")
        self.current_method_var = tk.StringVar()
        self.current_method_var.set("No method has been run yet.")
        self.fleet_summary_var = tk.StringVar()
        self.refresh_fleet_summary()

        self.build_layout()
        self.render_canvas()

    def build_methods(self):
        return [
            MethodChoice("M1", "Array", "FIFO", ArrayDS, self.fifo_strategy, COLORS["cyan"]),
            MethodChoice("M2", "Array", "Priority", ArrayDS, self.priority_strategy, COLORS["cyan"]),
            MethodChoice("M3", "Linked List", "FIFO", LinkedListDS, self.fifo_strategy, COLORS["green"]),
            MethodChoice("M4", "Linked List", "Priority", LinkedListDS, self.priority_strategy, COLORS["green"]),
            MethodChoice("M5", "Heap", "FIFO", HeapDS, self.fifo_strategy, COLORS["yellow"]),
            MethodChoice("M6", "Heap", "Priority", HeapDS, self.priority_strategy, COLORS["yellow"]),
        ]

    def build_layout(self):
        main = tk.Frame(self.root, bg=COLORS["bg"])
        main.pack(fill="both", expand=True)
        main.grid_columnconfigure(0, weight=3, minsize=520)
        main.grid_columnconfigure(1, weight=2, minsize=420)
        main.grid_rowconfigure(0, weight=1)

        left_panel = tk.Frame(main, bg=COLORS["panel"], highlightthickness=1)
        left_panel.configure(highlightbackground=COLORS["border"])
        left_panel.grid(row=0, column=0, sticky="nsew", padx=(16, 8), pady=16)
        left_panel.grid_rowconfigure(1, weight=1)
        left_panel.grid_columnconfigure(0, weight=1)

        right_panel = tk.Frame(main, bg=COLORS["panel"], highlightthickness=1)
        right_panel.configure(highlightbackground=COLORS["border"])
        right_panel.grid(row=0, column=1, sticky="nsew", padx=(8, 16), pady=16)
        right_panel.grid_columnconfigure(0, weight=1)
        right_panel.grid_rowconfigure(2, weight=1)

        self.build_left_panel(left_panel)
        self.build_right_panel(right_panel)

    def build_left_panel(self, parent):
        header = tk.Frame(parent, bg=COLORS["panel"])
        header.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 8))
        header.grid_columnconfigure(0, weight=1)

        title = tk.Label(
            header,
            text="Animated Anchorage Dispatch",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=("Segoe UI", 18, "bold"),
            anchor="w",
        )
        title.grid(row=0, column=0, sticky="ew")

        subtitle = tk.Label(
            header,
            textvariable=self.fleet_summary_var,
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=("Segoe UI", 10),
            anchor="w",
        )
        subtitle.grid(row=1, column=0, sticky="ew", pady=(4, 0))

        self.canvas = tk.Canvas(
            parent,
            bg=COLORS["ocean_deep"],
            highlightthickness=0,
        )
        self.canvas.grid(row=1, column=0, sticky="nsew", padx=18, pady=8)
        self.canvas.bind("<Configure>", self.on_canvas_resize)

        bottom = tk.Frame(parent, bg=COLORS["panel"])
        bottom.grid(row=2, column=0, sticky="ew", padx=18, pady=(8, 16))
        bottom.grid_columnconfigure(0, weight=1)
        bottom.grid_columnconfigure(1, weight=1)
        bottom.grid_columnconfigure(2, weight=1)

        pause_btn = self.make_button(
            bottom,
            "Pause Simulation",
            self.pause_simulation,
            bg="#142b3a",
            fg=COLORS["text"],
            active_bg="#18384c",
        )
        pause_btn.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        resume_btn = self.make_button(
            bottom,
            "Resume Simulation",
            self.resume_simulation,
            bg="#123626",
            fg=COLORS["text"],
            active_bg="#174d35",
        )
        resume_btn.grid(row=0, column=1, sticky="ew", padx=8)

        reset_anim_btn = self.make_button(
            bottom,
            "Restart Animation",
            self.restart_animation,
            bg="#2a2438",
            fg=COLORS["text"],
            active_bg="#3a3150",
        )
        reset_anim_btn.grid(row=0, column=2, sticky="ew", padx=(8, 0))

    def build_right_panel(self, parent):
        header = tk.Frame(parent, bg=COLORS["panel"])
        header.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 8))
        header.grid_columnconfigure(0, weight=1)

        title = tk.Label(
            header,
            text="Control and Comparison Dashboard",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=("Segoe UI", 17, "bold"),
            anchor="w",
        )
        title.grid(row=0, column=0, sticky="ew")

        status = tk.Label(
            header,
            textvariable=self.status_var,
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=("Segoe UI", 10),
            anchor="w",
            wraplength=460,
            justify="left",
        )
        status.grid(row=1, column=0, sticky="ew", pady=(4, 0))

        self.build_method_buttons(parent)
        self.build_comparison_matrix(parent)
        self.build_dashboard_footer(parent)

    def build_method_buttons(self, parent):
        button_frame = tk.Frame(parent, bg=COLORS["panel"])
        button_frame.grid(row=1, column=0, sticky="ew", padx=18, pady=(8, 10))
        button_frame.grid_columnconfigure(0, weight=1)
        button_frame.grid_columnconfigure(1, weight=1)

        grid_order = [
            ("M1", "M2"),
            ("M3", "M4"),
            ("M5", "M6"),
        ]

        for row_index, row_codes in enumerate(grid_order):
            button_frame.grid_rowconfigure(row_index, weight=1)
            for column_index, code in enumerate(row_codes):
                method = self.method_by_code[code]
                button = self.make_button(
                    button_frame,
                    method.button_text(),
                    lambda selected_code=code: self.run_method(selected_code),
                    bg="#0d2432",
                    fg=COLORS["text"],
                    active_bg="#12374c",
                )
                button.configure(
                    highlightthickness=1,
                    highlightbackground=method.accent,
                    font=("Segoe UI", 10, "bold"),
                    pady=10,
                )
                button.grid(
                    row=row_index,
                    column=column_index,
                    sticky="nsew",
                    padx=6,
                    pady=6,
                )
                self.method_buttons[code] = button

    def build_comparison_matrix(self, parent):
        matrix_outer = tk.Frame(parent, bg=COLORS["panel"])
        matrix_outer.grid(row=2, column=0, sticky="nsew", padx=18, pady=8)
        matrix_outer.grid_columnconfigure(0, weight=1)
        matrix_outer.grid_rowconfigure(1, weight=0)
        matrix_outer.grid_rowconfigure(2, weight=1)

        matrix_title = tk.Label(
            matrix_outer,
            text="Comparison Schedule / Matrix",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=("Segoe UI", 13, "bold"),
            anchor="w",
        )
        matrix_title.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        table = tk.Frame(matrix_outer, bg=COLORS["border"])
        table.grid(row=1, column=0, sticky="ew")
        table.grid_columnconfigure(0, weight=2)
        for column in range(1, 7):
            table.grid_columnconfigure(column, weight=1)

        self.make_table_cell(table, "KPI", 0, 0, is_header=True, accent=COLORS["muted"])
        for column, method in enumerate(self.methods, start=1):
            self.make_table_cell(
                table,
                method.code,
                0,
                column,
                is_header=True,
                accent=method.accent,
            )

        kpi_rows = [
            "CPU Time",
            "Memory Shifts",
            "Comparisons",
            "Critical Avg Wait",
            "Critical Throughput",
        ]

        for row, kpi_name in enumerate(kpi_rows, start=1):
            self.make_table_cell(
                table,
                kpi_name,
                row,
                0,
                is_header=True,
                accent=COLORS["muted"],
            )

            for column, method in enumerate(self.methods, start=1):
                variable = tk.StringVar(value="-")
                self.result_vars[(method.code, kpi_name)] = variable
                self.make_table_cell(
                    table,
                    "",
                    row,
                    column,
                    text_variable=variable,
                    is_header=False,
                    accent=method.accent,
                )

        self.build_live_charts(matrix_outer)

    def build_live_charts(self, parent):
        chart_frame = tk.Frame(parent, bg=COLORS["panel"])
        chart_frame.grid(row=2, column=0, sticky="nsew", pady=(12, 0))
        chart_frame.grid_columnconfigure(0, weight=1)
        chart_frame.grid_columnconfigure(1, weight=1)
        chart_frame.grid_rowconfigure(1, weight=1)

        title = tk.Label(
            chart_frame,
            text="Live KPI Bar Graphs",
            bg=COLORS["panel"],
            fg=COLORS["text"],
            font=("Segoe UI", 12, "bold"),
            anchor="w",
        )
        title.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))

        cpu_canvas = tk.Canvas(chart_frame, bg=COLORS["table"], highlightthickness=1)
        cpu_canvas.configure(highlightbackground=COLORS["border"])
        cpu_canvas.grid(row=1, column=0, sticky="nsew", padx=(0, 6))
        cpu_canvas.bind("<Configure>", lambda event: self.draw_bar_charts())

        shift_canvas = tk.Canvas(chart_frame, bg=COLORS["table"], highlightthickness=1)
        shift_canvas.configure(highlightbackground=COLORS["border"])
        shift_canvas.grid(row=1, column=1, sticky="nsew", padx=(6, 0))
        shift_canvas.bind("<Configure>", lambda event: self.draw_bar_charts())

        self.chart_canvases["cpu"] = cpu_canvas
        self.chart_canvases["shifts"] = shift_canvas

    def build_dashboard_footer(self, parent):
        footer = tk.Frame(parent, bg=COLORS["panel"])
        footer.grid(row=3, column=0, sticky="ew", padx=18, pady=(10, 16))
        footer.grid_columnconfigure(0, weight=1)
        footer.grid_columnconfigure(1, weight=1)

        current = tk.Label(
            footer,
            textvariable=self.current_method_var,
            bg=COLORS["panel_alt"],
            fg=COLORS["text"],
            font=("Segoe UI", 10, "bold"),
            justify="left",
            anchor="w",
            padx=12,
            pady=10,
        )
        current.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))

        new_fleet_btn = self.make_button(
            footer,
            "Generate New Fleet",
            self.generate_new_fleet,
            bg="#142b3a",
            fg=COLORS["text"],
            active_bg="#18384c",
        )
        new_fleet_btn.grid(row=1, column=0, sticky="ew", padx=(0, 8))

        clear_btn = self.make_button(
            footer,
            "Clear Matrix",
            self.clear_matrix,
            bg="#2a2438",
            fg=COLORS["text"],
            active_bg="#3a3150",
        )
        clear_btn.grid(row=1, column=1, sticky="ew", padx=(8, 0))

    def make_button(self, parent, text, command, bg, fg, active_bg):
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=active_bg,
            activeforeground=fg,
            relief="flat",
            bd=0,
            cursor="hand2",
            font=("Segoe UI", 10, "bold"),
        )

    def play_start_sound(self):
        try:
            import winsound

            winsound.Beep(740, 65)
            winsound.Beep(980, 65)
        except Exception:
            try:
                self.root.bell()
            except Exception:
                pass

    def play_success_sound(self):
        try:
            import winsound

            winsound.Beep(1175, 45)
            winsound.Beep(1568, 55)
        except Exception:
            try:
                self.root.bell()
            except Exception:
                pass

    def make_table_cell(
        self,
        parent,
        text,
        row,
        column,
        text_variable=None,
        is_header=False,
        accent=None,
    ):
        bg = COLORS["panel_alt"] if is_header else COLORS["table"]
        fg = accent if is_header and accent else COLORS["text"]

        cell = tk.Label(
            parent,
            text=text,
            textvariable=text_variable,
            bg=bg,
            fg=fg,
            font=("Segoe UI", 8 if column > 0 else 9, "bold" if is_header else "normal"),
            padx=6,
            pady=8,
            wraplength=92,
            justify="center" if column > 0 else "left",
            anchor="center" if column > 0 else "w",
        )
        cell.grid(row=row, column=column, sticky="nsew", padx=1, pady=1)
        return cell

    def refresh_fleet_summary(self):
        self.fleet_summary_var.set(
            f"Fleet size: {SHIP_COUNT:,} ships | "
            f"Critical P5 ships: {self.fleet_factory.critical_count():,} | "
            f"Two berths: {BERTH_COUNT} ships every {SERVICE_TIME_MINUTES} min"
        )

    def run_method(self, method_code):
        method = self.method_by_code[method_code]
        data_structure = method.ds_class()
        metrics = KPITracker()

        self.cancel_animation()
        self.play_start_sound()
        self.status_var.set(f"Running {method.short_name()} on {SHIP_COUNT:,} ships...")
        self.root.update_idletasks()

        start_time = time.perf_counter()
        dispatch_order = method.strategy.run(
            data_structure,
            self.fleet_factory.get_ships(),
            metrics,
        )
        end_time = time.perf_counter()

        metrics.cpu_ms = (end_time - start_time) * 1000.0
        metrics.finalize_wait_kpis(dispatch_order)
        self.results[method.code] = metrics

        self.update_comparison_matrix(method, metrics)
        self.highlight_method_button(method.code)
        self.current_method_var.set(self.build_current_method_summary(method, metrics))
        self.status_var.set(
            f"Completed {method.short_name()}. "
            f"Animating first {min(ANIMATION_SHIP_LIMIT, len(dispatch_order))} ships in dual-berth cycles."
        )
        self.start_animation(dispatch_order, method)

    def update_comparison_matrix(self, method, metrics):
        values = metrics.display_values()

        for kpi_name, value in values.items():
            variable = self.result_vars.get((method.code, kpi_name))
            if variable is not None:
                variable.set(value)

        self.draw_bar_charts()

    def draw_bar_charts(self):
        if "cpu" not in self.chart_canvases or "shifts" not in self.chart_canvases:
            return

        self.draw_single_bar_chart(
            self.chart_canvases["cpu"],
            "CPU Time (ms)",
            lambda metrics: metrics.cpu_ms,
            "{:.2f}",
        )
        self.draw_single_bar_chart(
            self.chart_canvases["shifts"],
            "Memory Shifts",
            lambda metrics: metrics.memory_shifts,
            "{:,.0f}",
        )

    def draw_single_bar_chart(self, canvas, title, metric_getter, value_format):
        width = max(canvas.winfo_width(), 1)
        height = max(canvas.winfo_height(), 1)
        canvas.delete("all")

        canvas.create_text(
            12,
            14,
            text=title,
            fill=COLORS["text"],
            anchor="w",
            font=("Segoe UI", 9, "bold"),
        )

        values = []
        for method in self.methods:
            metrics = self.results.get(method.code)
            value = metric_getter(metrics) if metrics is not None else 0
            values.append(value)

        max_value = max(values) if values else 0
        if max_value <= 0:
            canvas.create_text(
                width // 2,
                height // 2,
                text="Run methods to populate chart",
                fill=COLORS["muted"],
                font=("Segoe UI", 8),
            )
            return

        left_pad = 28
        right_pad = 16
        top_pad = 34
        bottom_pad = 30
        chart_width = max(1, width - left_pad - right_pad)
        chart_height = max(1, height - top_pad - bottom_pad)
        bar_slot = chart_width / len(self.methods)
        bar_width = max(8, bar_slot * 0.58)

        canvas.create_line(
            left_pad,
            top_pad,
            left_pad,
            top_pad + chart_height,
            fill=COLORS["border"],
        )
        canvas.create_line(
            left_pad,
            top_pad + chart_height,
            width - right_pad,
            top_pad + chart_height,
            fill=COLORS["border"],
        )

        for index, method in enumerate(self.methods):
            value = values[index]
            bar_height = (value / max_value) * (chart_height - 12)
            x_center = left_pad + (index + 0.5) * bar_slot
            x1 = x_center - bar_width / 2
            x2 = x_center + bar_width / 2
            y1 = top_pad + chart_height - bar_height
            y2 = top_pad + chart_height

            canvas.create_rectangle(
                x1,
                y1,
                x2,
                y2,
                fill=method.accent,
                outline="",
            )
            canvas.create_rectangle(
                x1,
                y1,
                x2,
                y2,
                outline="#d9fbff",
                width=1,
            )
            canvas.create_text(
                x_center,
                height - 16,
                text=method.code,
                fill=COLORS["muted"],
                font=("Segoe UI", 8, "bold"),
            )

            if value > 0:
                label = value_format.format(value)
                canvas.create_text(
                    x_center,
                    max(top_pad + 8, y1 - 8),
                    text=label,
                    fill=COLORS["text"],
                    font=("Segoe UI", 7),
                )

    def build_current_method_summary(self, method, metrics):
        return (
            f"{method.short_name()} | "
            f"CPU {metrics.cpu_ms:.3f} ms | "
            f"Shifts {metrics.memory_shifts:,} | "
            f"Comparisons {metrics.comparisons:,} | "
            f"Critical wait {metrics.critical_avg_wait:.1f} min | "
            f"Critical throughput {metrics.critical_throughput:.1f}%"
        )

    def highlight_method_button(self, selected_code):
        for code, button in self.method_buttons.items():
            method = self.method_by_code[code]
            if code == selected_code:
                button.configure(bg=method.accent, fg=COLORS["bg"])
            else:
                button.configure(bg="#0d2432", fg=COLORS["text"])

    def generate_new_fleet(self):
        self.fleet_factory.regenerate()
        self.refresh_fleet_summary()
        self.clear_matrix()
        self.cancel_animation()
        self.current_method_var.set("New fleet generated. Run any method to compare results.")
        self.status_var.set("New 1,000-ship fleet is ready.")
        self.render_canvas()

    def clear_matrix(self):
        for variable in self.result_vars.values():
            variable.set("-")
        self.results = {}
        self.current_method_var.set("Comparison matrix cleared.")
        self.draw_bar_charts()

    def animation_cycle_count(self):
        return (len(self.animation_order) + BERTH_COUNT - 1) // BERTH_COUNT

    def start_animation(self, dispatch_order, method):
        self.animation_order = dispatch_order[:ANIMATION_SHIP_LIMIT]
        self.animation_method = method
        self.animation_cycle_index = 0
        self.animation_frame = 0
        self.is_paused = False
        self.render_canvas()
        self.schedule_next_animation_frame()

    def restart_animation(self):
        if not self.animation_order:
            self.status_var.set("Run a dispatch method first, then restart the animation.")
            return

        self.cancel_animation(keep_order=True)
        self.animation_cycle_index = 0
        self.animation_frame = 0
        self.is_paused = False
        self.status_var.set("Animation restarted.")
        self.render_canvas()
        self.schedule_next_animation_frame()

    def pause_simulation(self):
        if self.after_id is not None:
            self.root.after_cancel(self.after_id)
            self.after_id = None

        if self.animation_order and self.animation_cycle_index < self.animation_cycle_count():
            self.is_paused = True
            self.status_var.set("Simulation paused. Press Resume Simulation to continue.")
        else:
            self.status_var.set("No active animation is running.")

    def resume_simulation(self):
        if not self.animation_order:
            self.status_var.set("Run a dispatch method first, then resume the animation.")
            return

        if self.animation_cycle_index >= self.animation_cycle_count():
            self.status_var.set("The current animation already finished. Use Restart Animation.")
            return

        self.is_paused = False
        self.status_var.set("Simulation resumed.")
        if self.after_id is None:
            self.schedule_next_animation_frame()

    def cancel_animation(self, keep_order=False):
        if self.after_id is not None:
            self.root.after_cancel(self.after_id)
            self.after_id = None

        self.is_paused = False
        self.animation_cycle_index = 0
        self.animation_frame = 0

        if not keep_order:
            self.animation_order = []
            self.animation_method = None

    def schedule_next_animation_frame(self):
        if self.is_paused:
            return

        if self.after_id is not None:
            self.root.after_cancel(self.after_id)

        self.after_id = self.root.after(ANIMATION_STEP_MS, self.animate_step)

    def animate_step(self):
        self.after_id = None

        if self.is_paused:
            return

        if self.animation_cycle_index >= self.animation_cycle_count():
            self.render_canvas()
            self.status_var.set("Animation complete. Run another method to compare it.")
            return

        self.animation_frame += 1
        if self.animation_frame > ANIMATION_FRAMES_PER_SHIP:
            self.play_success_sound()
            self.animation_frame = 0
            self.animation_cycle_index += 1

        self.render_canvas()
        self.schedule_next_animation_frame()

    def on_canvas_resize(self, event):
        self.render_canvas()

    def render_canvas(self):
        if not hasattr(self, "canvas"):
            return

        width = max(self.canvas.winfo_width(), 1)
        height = max(self.canvas.winfo_height(), 1)

        self.canvas.delete("all")
        self.draw_ocean_background(width, height)
        self.draw_dispatch_route(width, height)
        self.draw_dock(width, height)
        self.draw_waiting_queue(width, height)
        self.draw_active_ships(width, height)
        self.draw_canvas_overlay(width, height)

    def draw_ocean_background(self, width, height):
        band_height = max(height // 8, 1)
        ocean_colors = [
            COLORS["ocean_top"],
            "#082b3f",
            COLORS["ocean_mid"],
            "#052f44",
            "#052a3d",
            "#042333",
            COLORS["ocean_deep"],
            "#02131c",
        ]

        for index, color in enumerate(ocean_colors):
            y1 = index * band_height
            y2 = height if index == len(ocean_colors) - 1 else (index + 1) * band_height
            self.canvas.create_rectangle(0, y1, width, y2, fill=color, outline="")

        for offset in range(0, width + 160, 160):
            y = int(height * 0.35) + (offset // 160 % 3) * 34
            self.canvas.create_line(
                offset,
                y,
                offset + 70,
                y - 12,
                offset + 145,
                y,
                fill="#0b5a78",
                width=2,
                smooth=True,
            )

    def draw_dispatch_route(self, width, height):
        for berth_index in range(BERTH_COUNT):
            start_x, start_y = self.route_start(width, height, berth_index)
            end_x, end_y = self.route_end(width, height, berth_index)
            route_color = COLORS["cyan"] if berth_index == 0 else COLORS["green"]

            self.canvas.create_line(
                start_x,
                start_y,
                end_x,
                end_y,
                fill=route_color,
                width=2,
                dash=(8, 10),
            )
            self.canvas.create_oval(
                start_x - 7,
                start_y - 7,
                start_x + 7,
                start_y + 7,
                outline=route_color,
                width=2,
            )
            self.canvas.create_oval(
                end_x - 9,
                end_y - 9,
                end_x + 9,
                end_y + 9,
                outline=route_color,
                width=2,
            )

    def draw_dock(self, width, height):
        dock_x = int(width * 0.72)
        dock_w = max(int(width * 0.24), 130)
        dock_top = int(height * 0.25)
        dock_bottom = int(height * 0.78)

        self.canvas.create_rectangle(
            dock_x,
            dock_top,
            width + 10,
            dock_bottom,
            fill=COLORS["dock"],
            outline=COLORS["dock_edge"],
            width=2,
        )

        berth_names = ["UPPER BERTH", "LOWER BERTH"]
        for berth_index in range(BERTH_COUNT):
            berth_y = self.route_end(width, height, berth_index)[1]
            berth_color = COLORS["cyan"] if berth_index == 0 else COLORS["green"]

            self.canvas.create_rectangle(
                dock_x + 8,
                berth_y - 28,
                width - 18,
                berth_y + 28,
                fill="#111f29",
                outline=berth_color,
                width=2,
            )
            self.canvas.create_line(
                dock_x + 8,
                berth_y + 34,
                width - 18,
                berth_y + 34,
                fill=COLORS["dock_edge"],
                width=5,
            )
            self.canvas.create_text(
                dock_x + 18,
                berth_y - 19,
                text=berth_names[berth_index],
                fill=berth_color,
                anchor="w",
                font=("Segoe UI", 9, "bold"),
            )

            for post_x in range(dock_x + 22, width - 24, 40):
                self.canvas.create_rectangle(
                    post_x,
                    berth_y + 34,
                    post_x + 12,
                    berth_y + 64,
                    fill="#1b2b36",
                    outline="#355362",
                )

        crane_x = dock_x + dock_w // 2
        crane_y = dock_top - 8
        self.canvas.create_line(
            crane_x,
            dock_bottom - 8,
            crane_x,
            max(30, crane_y - 76),
            fill=COLORS["yellow"],
            width=6,
        )
        self.canvas.create_line(
            crane_x,
            max(30, crane_y - 76),
            min(width - 24, crane_x + 98),
            max(42, crane_y - 42),
            fill=COLORS["yellow"],
            width=5,
        )
        self.canvas.create_line(
            min(width - 28, crane_x + 90),
            max(42, crane_y - 42),
            min(width - 28, crane_x + 90),
            crane_y + 20,
            fill=COLORS["yellow"],
            width=2,
        )
        self.canvas.create_text(
            dock_x + 18,
            dock_top + 12,
            text="DUAL DOCK",
            fill=COLORS["text"],
            anchor="nw",
            font=("Segoe UI", 12, "bold"),
        )

    def draw_waiting_queue(self, width, height):
        if self.animation_order:
            next_index = (self.animation_cycle_index + 1) * BERTH_COUNT
            queue_source = self.animation_order[next_index:]
        else:
            queue_source = self.fleet_factory.get_ships()[:ANIMATION_SHIP_LIMIT]

        max_visible = min(9, len(queue_source))
        if max_visible == 0:
            return

        top = int(height * 0.15)
        spacing = max(34, int((height * 0.60) / max_visible))

        self.canvas.create_text(
            26,
            max(24, top - 34),
            text="ANCHORAGE QUEUE",
            fill=COLORS["muted"],
            anchor="w",
            font=("Segoe UI", 10, "bold"),
        )

        for index in range(max_visible):
            ship = queue_source[index]
            y = top + index * spacing
            self.draw_ship_shape(52, y, ship, scale=0.56, label=False)

    def draw_active_ships(self, width, height):
        if not self.animation_order:
            return

        if self.animation_cycle_index >= self.animation_cycle_count():
            return

        progress = self.animation_frame / ANIMATION_FRAMES_PER_SHIP
        smooth_progress = progress * progress * (3 - 2 * progress)
        cycle_start = self.animation_cycle_index * BERTH_COUNT

        for berth_index in range(BERTH_COUNT):
            ship_index = cycle_start + berth_index
            if ship_index >= len(self.animation_order):
                continue

            ship = self.animation_order[ship_index]
            start_x, start_y = self.route_start(width, height, berth_index)
            end_x, end_y = self.route_end(width, height, berth_index)
            x = start_x + (end_x - start_x) * smooth_progress
            y = start_y + (end_y - start_y) * smooth_progress

            self.draw_ship_shape(
                x,
                y,
                ship,
                scale=0.94,
                label=True,
                show_wake=True,
                progress=smooth_progress,
            )

    def draw_canvas_overlay(self, width, height):
        if self.animation_method is None:
            top_text = "Select M1-M6 to launch the dual-docking simulation."
            bottom_text = "Priority scale: P5 is critical/highest, P1 is lowest."
        else:
            top_text = self.animation_method.short_name()
            shown = min(ANIMATION_SHIP_LIMIT, len(self.animation_order))
            current = min((self.animation_cycle_index + 1) * BERTH_COUNT, shown)
            cycle_count = self.animation_cycle_count()
            bottom_text = (
                f"Visual dispatch {current}/{shown} | "
                f"Cycle {min(self.animation_cycle_index + 1, cycle_count)}/{cycle_count} | "
                f"Full simulation: {SHIP_COUNT:,} ships"
            )

        self.canvas.create_rectangle(
            18,
            height - 78,
            min(width - 18, 590),
            height - 18,
            fill="#06131b",
            outline=COLORS["border"],
        )
        self.canvas.create_text(
            34,
            height - 60,
            text=top_text,
            fill=COLORS["text"],
            anchor="w",
            font=("Segoe UI", 11, "bold"),
        )
        self.canvas.create_text(
            34,
            height - 34,
            text=bottom_text,
            fill=COLORS["muted"],
            anchor="w",
            font=("Segoe UI", 9),
        )

    def draw_ship_shape(self, x, y, ship, scale=1.0, label=True, show_wake=False, progress=0.0):
        width = 90 * scale
        height = 34 * scale
        x = float(x)
        y = float(y)
        hull_color = PRIORITY_COLORS.get(ship.urgency_score, COLORS["cyan"])
        cabin_color = "#e8f8ff"
        text_color = COLORS["text"] if ship.urgency_score == 1 else COLORS["bg"]

        if show_wake:
            wake_alpha_offset = 1 + progress * 12
            for wake_index in range(3):
                wake_y = y + height * (0.42 + wake_index * 0.18)
                wake_x = x - width * (0.18 + wake_index * 0.16) - wake_alpha_offset
                self.canvas.create_line(
                    wake_x,
                    wake_y,
                    wake_x - width * 0.28,
                    wake_y + height * 0.10,
                    wake_x - width * 0.52,
                    wake_y - height * 0.02,
                    fill="#b9efff",
                    width=max(1, int(2 * scale)),
                    smooth=True,
                )

        self.canvas.create_polygon(
            x,
            y,
            x + width * 0.78,
            y,
            x + width * 1.02,
            y + height * 0.44,
            x + width * 0.84,
            y + height,
            x + width * 0.12,
            y + height,
            x - width * 0.06,
            y + height * 0.48,
            fill=hull_color,
            outline="#f3fdff",
            width=max(1, int(2 * scale)),
        )
        self.canvas.create_line(
            x + width * 0.10,
            y + height * 0.72,
            x + width * 0.84,
            y + height * 0.72,
            fill="#07313d",
            width=max(1, int(2 * scale)),
        )

        self.canvas.create_rectangle(
            x + width * 0.22,
            y - height * 0.50,
            x + width * 0.58,
            y + height * 0.10,
            fill=cabin_color,
            outline="#b8ddea",
            width=1,
        )
        self.canvas.create_rectangle(
            x + width * 0.58,
            y - height * 0.32,
            x + width * 0.76,
            y + height * 0.10,
            fill="#f7fdff",
            outline="#b8ddea",
            width=1,
        )

        for window_index in range(4):
            window_x = x + width * (0.27 + window_index * 0.105)
            self.canvas.create_rectangle(
                window_x,
                y - height * 0.32,
                window_x + width * 0.055,
                y - height * 0.16,
                fill="#113a52",
                outline="",
            )

        stack_x = x + width * 0.38
        self.canvas.create_rectangle(
            stack_x,
            y - height * 0.76,
            stack_x + width * 0.10,
            y - height * 0.50,
            fill="#2d3942",
            outline="#9fb0bb",
        )
        self.canvas.create_rectangle(
            stack_x - width * 0.01,
            y - height * 0.82,
            stack_x + width * 0.11,
            y - height * 0.75,
            fill="#151d24",
            outline="",
        )

        smoke_shift = progress * width * 0.08 if show_wake else 0
        for smoke_index in range(2):
            radius = (5 + smoke_index * 2) * scale
            smoke_x = stack_x + width * (0.02 - smoke_index * 0.08) - smoke_shift
            smoke_y = y - height * (0.95 + smoke_index * 0.20)
            self.canvas.create_oval(
                smoke_x - radius,
                smoke_y - radius,
                smoke_x + radius,
                smoke_y + radius,
                fill="#dce8ed",
                outline="",
            )

        priority_text = f"P{ship.urgency_score}"
        self.canvas.create_text(
            x + width * 0.46,
            y + height * 0.55,
            text=priority_text,
            fill=text_color,
            font=("Segoe UI", max(7, int(10 * scale)), "bold"),
        )

        if label:
            label_text = f"{ship.ship_id}  Priority {ship.urgency_score}"
            self.canvas.create_text(
                x + width * 0.50,
                y - height * 1.08,
                text=label_text,
                fill=COLORS["text"],
                font=("Segoe UI", max(8, int(10 * scale)), "bold"),
            )

    def route_start(self, width, height, berth_index=0):
        x = int(width * 0.15)
        y = int(height * (0.38 if berth_index == 0 else 0.55))
        return x, y

    def route_end(self, width, height, berth_index=0):
        x = int(width * 0.705)
        y = int(height * (0.38 if berth_index == 0 else 0.62))
        return x, y


# Program entry point. Running this file starts the Tkinter application.
def main():
    root = tk.Tk()
    app = PortDispatchApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()