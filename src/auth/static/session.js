// When the session has expired the callbacks answer 401: go back to the login page.
const originalFetch = window.fetch;
window.fetch = async (...args) => {
    const response = await originalFetch(...args);
    if (response.status === 401) {
        window.location.href = "/login";
        return new Promise(() => {});   // never answered: Dash cannot read a 401 without an error
    }
    return response;
};
