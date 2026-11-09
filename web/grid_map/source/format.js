/*
format.js: how are numbers written on the page?

Where it sits in the pipeline (PLAN.md section 6):
    The popups (components/Popups.jsx) and the side panel (components/SidePanel.jsx) write every
    number through these two functions, so "1,250" and "63,810 MW" look the same everywhere.

-----------------------------------------------------------------------------------------------------------------

formatNumber(value, decimals)      Section 1
formatKv(voltages)                 Section 2
*/





// SECTION 1 - A NUMBER WITH THOUSANDS COMMAS --------------------------------------------------
export function formatNumber(value, decimals = 0) {
    /*
    What:   Writes a number with thousands commas and a fixed number of decimals.
    Input:  value     a number from the data, e.g. 63810 or 0.00295
            decimals  how many decimals to show (0 unless given)
    Output: text, e.g. "63,810" or "0.00295"
    Why:    Large numbers are easier to read with commas; the data itself is never rounded.
    */

    return value.toLocaleString("en-US", {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
    });
}





// SECTION 2 - A LIST OF VOLTAGES --------------------------------------------------------------
export function formatKv(voltages) {
    /*
    What:   Writes a list of voltages, highest first, e.g. "230 / 115 kV".
    Input:  voltages  a list of numbers in kV, as Python wrote them (highest first)
    Output: text
    Why:    Substations and corridors list all their voltages; this writes them one way everywhere.
    */

    // Whole voltages without decimals (115), generator terminals with one (13.8)
    const texts = [];
    for (const voltage of voltages) {
        let decimals = 0;
        if (voltage % 1 !== 0) {
            decimals = 1;
        }
        texts.push(formatNumber(voltage, decimals));
    }
    return texts.join(" / ") + " kV";
}
