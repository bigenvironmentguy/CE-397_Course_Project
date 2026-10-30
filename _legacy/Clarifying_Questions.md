# Clarifying Questions  
  
**Product and Scope:**  
1. I would like the first iteration deliverable to simply be a Map of the synthetic grid in which, after I run the DCOPF of the current time series data, I'll be able to see the prices of each node. We can add more complexity to this as we go on. It doesn't necessarily replace the congestion predictor, as the project's main claim, but it will at least serve as a stepping stone. My rationale is that we need to first do the basics, which is to intuitively understand and visualize what different variables do to an ERCOT-shaped grid after a DCOPF. Then we can play around with changing variables, adding error forecast, and then predicting. Actually something that I just thought of as well is that not only would we like to run the DCOPF at a particular moment in time, but we would also like to simulate what a year would look like. For example we can have the year time series that is listed in hourly intervals and then we'll have another time series that is only for one day or maybe a week (but it is in 15- or 5-minute intervals). From there we could simulate in this dashboard how that day or week would progress live, given the variables.   
2. This tool will be a first iteration of what we will ultimately submit as our course project. Just a little bit more context: not only will the professor see this as our course project during the presentation, but he has also asked us to submit whatever we come up with to a competition of some sort. I don't know the specifics about this competition, but I would still like to submit a good product.   
3. Do not concern yourself with the final presentation right now. The first deliverable should be something that I could accomplish today in the next few hours.   
4. The items you listed are definitely features I want this to include: node price map, constraint lists, shadow price, flow gates. As of right now the one additional thing that I want our product to have would be for us to be able to change parameters of the synthetic grid itself. For example we would like to see what would happen if there was suddenly a significant upgrade in the transmission capacity or if there was a significant buildout of batteries in a particular location.   
5. Yes the team agreed. The only caveat is that we have agreed on the surface level, though I'll be more able to show them what I actually mean once I have this first deliverable ready.   
  
It was only after answering these product and scope questions that I have come to the conclusion that I would like this product to function more like a dashboard and have the functionalities and behavior like PowerSignals. The only difference being: instead of this dashboard showing information and analysis about ERCOT, it will show the same figures but on the synthetic TAMU grid. This would allow us to simulate different scenarios and then see how they would behave.   
  
  
**The Map:**  
6. Our codebase will ideally consist of three main file types: Python, JavaScript, and HTML. The Python files will handle the bulk of data processing. Anything concerning derivations and optimizations will be handled by the Python scripts. The Python will take raw inputs in the form of the number of nodes, the specs of transmission lines and their locations, and the load and generation time series; then the Python scripts will output numbers that are actually useful and that we actually want to display on the product, which would be nodal prices, constraints, congestions, flow gates, etc. Then JavaScript and HTML will handle the frontend. JavaScript will intake all that data and prepare it in such a way that it can be spliced into a template HTML file. This HTML file will be a skeleton. It should not include any computations and should only include the frontend stuff. Then once the derived data is spliced into this new copy of the HTML template, that copy will then become the output of the codebase. From there we can send that dashboard to whoever needs it. This workflow allows us to still do what we're trying to do, but without getting into a web browser and getting too much in the bushes.   
7. The map should be toggleable and it should have the following options listed below.   
    * Transmission system (buses and lines)  
    * Generators  
    * Constraints  
    * Outages  
    * Nodal prices  
    * Live power  
8. The buses should not be colored by LMP by default. As in the list just up above of the toggleable map options, if someone only wants to look at the transmission system, then the buses should all be represented by dots of the same color. However if they turn on the Nodal Prices toggle, then those buses will be colored by LMP. And adding on to your other suggestions, yes, the lines would be colored by percentage loading and the generators would have their icons designed per their type.   
9. The first idea that comes to mind as to how to deal with transformers on the map would be to simply differentiate them from regular nodes. For example all the transmission lines would be the exact same. However while regular nodes would be a circle or a dot, the transformers could be a square or a triangle. This is assuming that a regular node and a transformer function and behave the exact same, with the only difference being that a transformer connects lines of different voltages. This idea still has to be evaluated in the next session.   
10. What you have listed right now seems okay: name, kV, flow, rating, LMP, $\mu_\ell$)  
11. This will be part of cleaning/synthesizing all the data that we have available. At the end I would like the codebase to only include the very necessary data. If this means redownloading all files, reading them, extracting only the valuable information, and then deleting the rest, so be it. In fact that has already been done. I've redownloaded all the other TAMU files so that you can look through it.   
  
**The “What If” Controls:**  
12. For this first prototype dashboard we'll not focus too much on the parameter changing. For now if we would like to have a different version with different variables and different parameters, we would have to go back to the CSV, edit the numbers there, and then run the pipeline again.   
13. Defining what "around" means will be something that we will only define later on once we focus on the parameter-changing aspect of this dashboard.   
14. All three kinds of change are valid but just like before we'll not focus these controls in this first prototype.   
15. The three ranges of time that you suggested are also valid: a single hour picked from the year, a range of hours as an animation, and the whole year summarized.   
  
**Weather Inputs:**  
16. Eventually I would like these conversions modeled.   
17. Historical 2016 data at plant locations. Also there is a possibility that we may edit the existing time series to better reflect 2026. That's because this historical data is over one decade old and there have been a lot of changes since then.   
18. We may assume that line ratings are independent of temperature. Having the line ratings be variable will introduce a lot of complexity. This is something that we should outright assume, state it up front, and move on.   
  
**DC-OPF and Data:**  
19. The class has not used any specific tool although my teammate has mentioned Gurobi in our last meeting. I'm okay with using Gurobi but I would like to learn about CVXPY in order to make the best decision for our scenario.   
20. In a perfect world I would also like to include the ramp rates, reserves, and N-1 security. However I need to first look at the entire dataset that I have at my disposal, see what's the best course of action, and then go on from there.   
21. What you suggested is fine: having the five CSVs you proposed inside a "processed" subfolder, along with a data dictionary file committed beside it.   
22. 0-based IDs are fine.   
23. Evaluates all the data that we have at our disposal. We can then figure out what to do with it.   
  
**The Handoff Package Itself:**  
24. Folder with several files (context, data dictionary, open questions)   
25. Only me   
26. Leave the roadmap alone until I decide and have a better grasp of where we're headed.   
27. The next sessions should not commit the work as it goes and this repo is shared with the team.   
  
  
  
  
  
  
  
  
  
  
  
  
  
  
  
  
  
  
  
  
  
  
