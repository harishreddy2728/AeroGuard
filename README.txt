AEROGUARD AI — RECOMMENDATION SCORE FIX
======================================

Files
-----
- app.py
- decision_agent.py

What this fixes
---------------
1. DecisionAgent previously produced a weighted PENALTY score:
   lower numbers meant better flights.
2. The dashboard displayed that number as an ordinary score out of 100,
   where users naturally expect higher to mean better.
3. The updated DecisionAgent converts each normalized cost into a weighted
   utility contribution, so higher scores now mean better relative matches.
4. Combined-priority and Balanced Option ranking now sort highest score first.
   Strict single-priority sorting (price-first, arrival-first, stops-first)
   remains unchanged.
5. Dashboard labels and score-breakdown factor names now match the actual
   DecisionAgent fields: price, duration, stops, arrival.
6. The dashboard explains that this is a relative ranking score, not a
   probability, live inventory confirmation, or booking guarantee.

Install
-------
1. Stop Streamlit in the terminal with Ctrl+C.
2. Back up these existing project files:
   - app.py
   - agents/decision_agent.py
3. Copy the included app.py to your project root, replacing the old app.py.
4. Copy the included decision_agent.py into agents/, replacing the old file.
5. Start the app again:
   streamlit run app.py
6. Submit a NEW recovery case to recalculate scores.

Important
---------
Existing cases stored in the current Streamlit session keep their old scores.
Create a new recovery case after restarting to see the corrected score.

Test performed
--------------
- Python syntax compilation passed for both files.
- DecisionAgent tested against the four flight examples supplied in the
  conversation with all four priorities selected.
- Expected ordering remained:
  QP1846, AI2986, AI2556, IX1242/IX2764.
- Corrected scores were approximately:
  99.02, 66.03, 63.00, 31.25.

The project has not been run end-to-end in your Windows virtual environment.
