// js/begin.js

document.addEventListener('DOMContentLoaded', function() {
    // Tab content logic
    document.querySelectorAll("#tab-content .content").forEach(function(el) {
        el.style.display = "none";
    });

    // Disable main search button initially
    var mainSearchButton = document.getElementById("mainSearchButton");
    if (mainSearchButton) mainSearchButton.disabled = true;

    // Enable/disable search button based on input
    var actionsInput = document.getElementById("actionsInput");
    if (actionsInput) {
        actionsInput.addEventListener("keyup", function() {
            if (this.value.length !== 0) {
                mainSearchButton.disabled = false;
            } else {
                mainSearchButton.disabled = true;
            }
        });

        // Placeholder logic
        var placeholder = actionsInput.getAttribute("value");
        var inputToggleClass = 'eg';

        actionsInput.classList.add(inputToggleClass);

        actionsInput.addEventListener("blur", function() {
            if (this.value === '') {
                this.classList.add(inputToggleClass);
                this.value = placeholder;
            }
        });

        actionsInput.addEventListener("focus", function() {
            if (this.classList.contains(inputToggleClass)) {
                this.classList.remove(inputToggleClass);
                this.value = '';
            }
        });
    }

    // Tab menu logic
    var menuTds = document.querySelectorAll("table#menu td");
    if (menuTds.length > 0) {
        menuTds[0].classList.add("active");
        var firstDiv = menuTds[0].querySelector("div");
        if (firstDiv) {
            firstDiv.insertAdjacentHTML('beforeend', '<span class="right"></span><span class="left"></span>');
            firstDiv.style.display = '';
        }
        var firstContent = document.querySelector("div.content");
        if (firstContent) firstContent.style.display = '';
    }

    menuTds.forEach(function(td) {
        td.addEventListener("click", function() {
            var activeTd = document.querySelector("table#menu td.active");
            if (activeTd) {
                var activeDiv = activeTd.querySelector("div");
                if (activeDiv) {
                    var left = activeDiv.querySelector('.left');
                    var right = activeDiv.querySelector('.right');
                    if (left) left.remove();
                    if (right) right.remove();
                }
                activeTd.classList.remove("active");
            }
            td.classList.add("active");
            var div = td.querySelector("div");
            if (div) {
                div.insertAdjacentHTML('beforeend', '<span class="right"></span><span class="left"></span>');
            }
            document.querySelectorAll("#tab-content .content").forEach(function(el) {
                el.style.display = "none";
            });
            var span = td.querySelector("span");
            if (span) {
                var activeTab = span.id.substring(3);
                var contentDiv = document.getElementById("content" + activeTab);
                if (contentDiv) contentDiv.style.display = '';
            }
        });
    });

    // Utility functions (if needed elsewhere)
    window.trimmer = function(grass, length) {
        if (!grass) return;
        grass = stripHTML(grass);
        if (grass.length > length) return grass.substring(0, length) + '...';
        return grass;
    };

    window.stripHTML = function(html) {
        var tmp = document.createElement("DIV");
        tmp.innerHTML = html;
        return tmp.textContent || tmp.innerText;
    };
});
