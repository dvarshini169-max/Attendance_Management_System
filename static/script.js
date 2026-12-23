const passwordInput = document.querySelector("#password");
const togglePassword = document.querySelector("#toggle-password");

if (passwordInput && togglePassword) {
    togglePassword.addEventListener("click", () => {
        const show = passwordInput.type === "password";
        passwordInput.type = show ? "text" : "password";
        togglePassword.textContent = show ? "Hide" : "Show";
        togglePassword.setAttribute("aria-label", show ? "Hide password" : "Show password");
    });
}

const roleInputs = document.querySelectorAll('input[name="role"]');
roleInputs.forEach((input) => {
    input.addEventListener("change", () => {
        const emailInput = document.querySelector("#email");
        if (!emailInput || emailInput.value) return;
        const demoEmails = {
            admin: "admin@attendance.com",
            teacher: "teacher@attendance.com",
            student: "student@example.com"
        };
        emailInput.placeholder = demoEmails[input.value];
    });
});

const greeting = document.querySelector("#greeting");
if (greeting) {
    const hour = new Date().getHours();
    greeting.textContent = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
}

const menuToggle = document.querySelector(".menu-toggle");
const sidebar = document.querySelector(".sidebar");
if (menuToggle && sidebar) {
    menuToggle.addEventListener("click", () => {
        const open = sidebar.classList.toggle("open");
        menuToggle.setAttribute("aria-expanded", String(open));
        menuToggle.setAttribute("aria-label", open ? "Close navigation" : "Open navigation");
        menuToggle.textContent = open ? "×" : "☰";
    });
}

const attendanceChartElement = document.querySelector("#attendance-chart-data");
if (attendanceChartElement) {
    const chartData = JSON.parse(attendanceChartElement.textContent);
    if (typeof Chart === "undefined") {
        document.querySelectorAll(".chart-container").forEach((container) => {
            const message = document.createElement("p");
            message.className = "chart-fallback";
            message.textContent = "Charts could not load. Check your internet connection and reload.";
            container.append(message);
        });
    } else {
        const chartColors = ["#0f766e", "#397fa3", "#c88a35", "#7d71b8"];
        const chartOptions = {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { labels: { color: "#536978", usePointStyle: true, boxWidth: 8 } }
            }
        };
        const subjectCanvas = document.querySelector("#subject-attendance-chart");
        if (subjectCanvas) {
            new Chart(subjectCanvas, {
                type: "bar",
                data: {
                    labels: chartData.subjectLabels,
                    datasets: [{
                        label: "Attendance %",
                        data: chartData.subjectRates,
                        backgroundColor: chartColors,
                        borderRadius: 7,
                        maxBarThickness: 54
                    }]
                },
                options: {
                    ...chartOptions,
                    scales: {
                        y: {
                            beginAtZero: true,
                            max: 100,
                            ticks: { stepSize: 20, color: "#82939d", callback: (value) => `${value}%` },
                            grid: { color: "#edf1f3" }
                        },
                        x: { ticks: { color: "#536978" }, grid: { display: false } }
                    },
                    plugins: {
                        ...chartOptions.plugins,
                        legend: { display: false },
                        tooltip: {
                            callbacks: {
                                label: (context) => context.raw === null
                                    ? "No records"
                                    : `Attendance: ${context.raw}%`
                            }
                        }
                    }
                }
            });
        }

        const splitCanvas = document.querySelector("#attendance-split-chart");
        if (splitCanvas) {
            new Chart(splitCanvas, {
                type: "doughnut",
                data: {
                    labels: ["Present", "Absent / late"],
                    datasets: [{
                        data: [chartData.present, chartData.notPresent],
                        backgroundColor: ["#16866f", "#e7a19a"],
                        borderColor: "#ffffff",
                        borderWidth: 4,
                        hoverOffset: 6
                    }]
                },
                options: {
                    ...chartOptions,
                    cutout: "68%",
                    plugins: {
                        ...chartOptions.plugins,
                        tooltip: {
                            callbacks: {
                                label: (context) => `${context.label}: ${context.raw}`
                            }
                        }
                    }
                }
            });
        }

        const dailyCanvas = document.querySelector("#daily-attendance-chart");
        if (dailyCanvas) {
            new Chart(dailyCanvas, {
                type: "line",
                data: {
                    labels: chartData.dateLabels,
                    datasets: [{
                        label: "Attendance %",
                        data: chartData.dateRates,
                        borderColor: "#0f766e",
                        backgroundColor: "rgba(15, 118, 110, .12)",
                        fill: true,
                        tension: .32,
                        pointRadius: 4,
                        pointHoverRadius: 6
                    }]
                },
                options: {
                    ...chartOptions,
                    scales: {
                        y: {
                            beginAtZero: true,
                            max: 100,
                            ticks: { stepSize: 20, color: "#82939d", callback: (value) => `${value}%` },
                            grid: { color: "#edf1f3" }
                        },
                        x: { ticks: { color: "#536978" }, grid: { display: false } }
                    },
                    plugins: {
                        ...chartOptions.plugins,
                        tooltip: {
                            callbacks: {
                                label: (context) => `Attendance: ${context.raw}%`
                            }
                        }
                    }
                }
            });
        }
    }
}

const attendanceView = document.querySelector("#attendance-view");
document.querySelectorAll("[data-view]").forEach((button) => {
    button.addEventListener("click", () => {
        if (attendanceView) attendanceView.value = button.dataset.view;
    });
});

document.querySelectorAll("form").forEach((form) => {
    form.addEventListener("submit", () => {
        const submit = form.querySelector('button[type="submit"]');
        if (submit) {
            submit.classList.add("is-loading");
            submit.disabled = true;
        }
    });
});