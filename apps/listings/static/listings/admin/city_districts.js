/* Update the district choices when the administrator changes the city. */
document.addEventListener("DOMContentLoaded", function () {
    const city = document.getElementById("id_city");
    const district = document.getElementById("id_city_district");
    if (!city || !district || !city.dataset.districtsUrl) return;

    const message = document.createElement("p");
    message.setAttribute("role", "status");
    district.parentElement.appendChild(message);
    let revision = 0;

    async function updateDistricts() {
        const currentRevision = ++revision;
        district.replaceChildren(new Option("---------", ""));
        message.textContent = "";
        district.disabled = true;
        if (!city.value) {
            district.disabled = false;
            return;
        }

        try {
            const url = new URL(city.dataset.districtsUrl, window.location.origin);
            url.searchParams.set("city", city.value);
            const response = await fetch(url, {credentials: "same-origin"});
            if (!response.ok) throw new Error("District request failed");
            const data = await response.json();
            if (currentRevision !== revision) return;
            for (const item of data.results) {
                district.add(new Option(item.name, item.id));
            }
        } catch (error) {
            if (currentRevision !== revision) return;
            message.textContent = "Could not load districts. Select the city again to retry.";
        } finally {
            if (currentRevision === revision) district.disabled = false;
        }
    }

    // Django's autocomplete uses Select2 and its jQuery change event.
    if (window.django && django.jQuery) {
        django.jQuery(city).on("change", updateDistricts);
    } else {
        city.addEventListener("change", updateDistricts);
    }
});
