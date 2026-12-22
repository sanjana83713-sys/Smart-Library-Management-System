document.addEventListener("DOMContentLoaded", () => {
  // 1. Login Role Tabs (Admin vs Student)
  const roleInput = document.getElementById("loginRoleInput");
  const identifierLabel = document.getElementById("identifierLabel");
  const roleTabs = document.querySelectorAll("#loginRoleTabs [data-role]");

  if (roleInput && identifierLabel && roleTabs.length > 0) {
    roleTabs.forEach((tab) => {
      tab.addEventListener("click", () => {
        const selectedRole = tab.getAttribute("data-role");
        roleInput.value = selectedRole;
        identifierLabel.textContent =
          selectedRole === "student" ? "Roll Number or Email" : "Username or Email";
      });
    });
  }

  // 2. Show/Hide Password Toggle
  document.querySelectorAll(".toggle-password").forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetId = btn.getAttribute("data-target");
      const input = document.getElementById(targetId);
      if (!input) return;

      const isHidden = input.type === "password";
      input.type = isHidden ? "text" : "password";
      btn.setAttribute("aria-pressed", String(isHidden));
      btn.setAttribute("aria-label", isHidden ? "Hide password" : "Show password");

      const icon = btn.querySelector("i");
      if (icon) {
        icon.classList.toggle("bi-eye", !isHidden);
        icon.classList.toggle("bi-eye-slash", isHidden);
      }
    });
  });

  // 3. Unobtrusive Confirmation for Delete / Return / Fine Actions
  document.querySelectorAll(".confirm-action-form").forEach((form) => {
    form.addEventListener("submit", (event) => {
      const message = form.getAttribute("data-confirm") || "Are you sure?";
      if (!window.confirm(message)) {
        event.preventDefault();
      }
    });
  });

  // 4. Print Report Button
  document.querySelectorAll(".print-report-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      window.print();
    });
  });
});
