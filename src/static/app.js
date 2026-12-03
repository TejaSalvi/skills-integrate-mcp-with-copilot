document.addEventListener("DOMContentLoaded", () => {
  const activitiesList = document.getElementById("activities-list");
  const activitySelect = document.getElementById("activity");
  const signupForm = document.getElementById("signup-form");
  const signupContainer = document.getElementById("signup-container");
  const messageDiv = document.getElementById("message");
  const accountButton = document.getElementById("account-button");
  const loginDialog = document.getElementById("login-dialog");
  const loginForm = document.getElementById("login-form");
  const loginMessage = document.getElementById("login-message");
  let csrfToken = "";
  let authenticated = false;

  function showMessage(element, text, className) {
    element.textContent = text;
    element.className = className;
    element.classList.remove("hidden");

    setTimeout(() => {
      element.classList.add("hidden");
    }, 5000);
  }

  function setAuthState(isAuthenticated, username = "") {
    authenticated = isAuthenticated;
    signupContainer.hidden = !authenticated;
    const icon = document.createElement("span");
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = "👤";
    accountButton.replaceChildren(
      icon,
      document.createTextNode(
        authenticated ? ` Sign out (${username})` : " Teacher login"
      )
    );
    accountButton.setAttribute(
      "aria-label",
      authenticated ? `Sign out ${username}` : "Teacher login"
    );
  }

  function addTextElement(parent, tagName, text, className) {
    const element = document.createElement(tagName);
    element.textContent = text;
    if (className) {
      element.className = className;
    }
    parent.appendChild(element);
    return element;
  }

  function renderActivity(name, details) {
    const activityCard = document.createElement("div");
    activityCard.className = "activity-card";
    addTextElement(activityCard, "h4", name);
    addTextElement(activityCard, "p", details.description);
    addTextElement(activityCard, "p", `Schedule: ${details.schedule}`);

    const spotsLeft = details.max_participants - details.participants.length;
    addTextElement(activityCard, "p", `Availability: ${spotsLeft} spots left`);

    const participantsContainer = document.createElement("div");
    participantsContainer.className = "participants-container";
    if (details.participants.length > 0) {
      const participantsSection = document.createElement("div");
      participantsSection.className = "participants-section";
      addTextElement(participantsSection, "h5", "Participants:");
      const participantsList = document.createElement("ul");
      participantsList.className = "participants-list";

      details.participants.forEach((email) => {
        const participant = document.createElement("li");
        addTextElement(participant, "span", email, "participant-email");
        if (authenticated) {
          const deleteButton = document.createElement("button");
          deleteButton.className = "delete-btn";
          deleteButton.type = "button";
          deleteButton.textContent = "Remove";
          deleteButton.setAttribute("aria-label", `Unregister ${email}`);
          deleteButton.addEventListener("click", () =>
            handleUnregister(name, email)
          );
          participant.appendChild(deleteButton);
        }
        participantsList.appendChild(participant);
      });

      participantsSection.appendChild(participantsList);
      participantsContainer.appendChild(participantsSection);
    } else {
      addTextElement(participantsContainer, "p", "No participants yet");
    }
    activityCard.appendChild(participantsContainer);
    activitiesList.appendChild(activityCard);

    const option = document.createElement("option");
    option.value = name;
    option.textContent = name;
    activitySelect.appendChild(option);
  }

  async function fetchActivities() {
    try {
      const response = await fetch("/activities");
      if (!response.ok) {
        throw new Error("Unable to load activities");
      }
      const activities = await response.json();
      activitiesList.replaceChildren();
      activitySelect.replaceChildren(new Option("-- Select an activity --", ""));
      Object.entries(activities).forEach(([name, details]) =>
        renderActivity(name, details)
      );
    } catch (error) {
      activitiesList.textContent =
        "Failed to load activities. Please try again later.";
      console.error("Error fetching activities:", error);
    }
  }

  async function checkSession() {
    try {
      const response = await fetch("/auth/session");
      if (!response.ok) {
        throw new Error("Unable to check teacher session");
      }
      const session = await response.json();
      csrfToken = session.csrf_token || "";
      setAuthState(session.authenticated, session.username || "");
    } catch (error) {
      csrfToken = "";
      setAuthState(false);
      console.error("Error checking teacher session:", error);
    }
  }

  async function handleUnregister(activity, email) {
    try {
      const response = await fetch(
        `/activities/${encodeURIComponent(
          activity
        )}/unregister?email=${encodeURIComponent(email)}`,
        {
          method: "DELETE",
          headers: { "X-CSRF-Token": csrfToken },
        }
      );
      const result = await response.json();

      if (!response.ok) {
        if (response.status === 401) {
          csrfToken = "";
          setAuthState(false);
        }
        throw new Error(result.detail || "Unable to unregister student");
      }

      showMessage(messageDiv, result.message, "success");
      await fetchActivities();
    } catch (error) {
      showMessage(messageDiv, error.message, "error");
      console.error("Error unregistering:", error);
    }
  }

  accountButton.addEventListener("click", async () => {
    if (!authenticated) {
      loginMessage.classList.add("hidden");
      loginDialog.showModal();
      return;
    }

    try {
      const response = await fetch("/auth/logout", {
        method: "POST",
        headers: { "X-CSRF-Token": csrfToken },
      });
      const result = await response.json();
      if (!response.ok) {
        if (response.status === 401) {
          csrfToken = "";
          setAuthState(false);
          await fetchActivities();
        }
        throw new Error(result.detail || "Unable to log out");
      }
      csrfToken = "";
      setAuthState(false);
      await fetchActivities();
    } catch (error) {
      showMessage(loginMessage, error.message, "error");
      loginDialog.showModal();
      console.error("Error logging out:", error);
    }
  });

  document.getElementById("cancel-login").addEventListener("click", () => {
    loginDialog.close();
  });

  loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const formData = new FormData(loginForm);

    try {
      const response = await fetch("/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: formData.get("username"),
          password: formData.get("password"),
        }),
      });
      const result = await response.json();
      if (!response.ok) {
        throw new Error(result.detail || "Unable to log in");
      }

      csrfToken = result.csrf_token;
      setAuthState(true, result.username);
      loginForm.reset();
      loginDialog.close();
      await fetchActivities();
    } catch (error) {
      showMessage(loginMessage, error.message, "error");
      console.error("Error logging in:", error);
    }
  });

  signupForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const email = document.getElementById("email").value;
    const activity = activitySelect.value;

    try {
      const response = await fetch(
        `/activities/${encodeURIComponent(
          activity
        )}/signup?email=${encodeURIComponent(email)}`,
        {
          method: "POST",
          headers: { "X-CSRF-Token": csrfToken },
        }
      );
      const result = await response.json();

      if (!response.ok) {
        if (response.status === 401) {
          csrfToken = "";
          setAuthState(false);
        }
        throw new Error(result.detail || "Unable to sign up student");
      }

      showMessage(messageDiv, result.message, "success");
      signupForm.reset();
      await fetchActivities();
    } catch (error) {
      showMessage(messageDiv, error.message, "error");
      console.error("Error signing up:", error);
    }
  });

  checkSession().then(fetchActivities);
});
