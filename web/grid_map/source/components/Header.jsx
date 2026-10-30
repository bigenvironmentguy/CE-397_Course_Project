/*
Header.jsx: what does the bar across the top of the page say?

Where it sits in the pipeline (PLAN.md section 6):
    Page.jsx draws it above the map and the side panel.

Receives:
    theme           "light" or "dark", the current theme
    onToggleTheme   Page.jsx's function that switches between the two

Draws:
    the page title, one line saying where the grid comes from, and the theme button
*/





// SECTION 1 - THE HEADER BAR -----------------------------------------------------------------
export default function Header({ theme, onToggleTheme }) {
    /*
    What:   Draws the title, the source line and the light/dark button.
    Input:  as listed in the header
    Output: a <header> element (its look is in styles.css Section 3)
    Why:    Anyone opening the file cold sees first what the map is and where it comes from.
            No numbers here: every number on the page comes from the data (PLAN 6.2).
    */

    // The button names the theme it switches TO
    let buttonText = "Dark map";
    if (theme === "dark") {
        buttonText = "Light map";
    }

    return (
        <header className="page-header">
            <h1 className="page-title">ACTIVSg2000: a synthetic Texas grid</h1>
            <p className="page-source">Texas A&M's ACTIVSg2000 test case, built from its MATPOWER and PowerWorld files</p>
            <button className="theme-button" onClick={onToggleTheme}>{buttonText}</button>
        </header>
    );
}
