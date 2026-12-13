# Compare iontophoresis electrode layouts

```labkit-change
id: CHG-20261210-iontophoresis-design
date: 2026-12-10
type: feat
compatibility: compatible
component: labkit_IontophoresisDesign_app | new -> 1.0.0
component: labkit.app | 3.7.5 -> 3.8.0
```

## Why

A designer needs to see how several pads sharing a terminal redistribute current before choosing a layout for measurement.

## What changed

The Python package provides area calculations only. Enter exposed anode area and delivered current to estimate mean current density, charge, gel volume and initial drug mass. Inlet diameter determines opening area. Use MATLAB for geometry, field and sweat simulations.

DXF import reconstructs selectable contact regions on a background worker (on the client with cancellation checkpoints for R2022b) and offers cancellation during long reads. The board supports editing, measurement, Boolean subtraction with undo and DXF export. The grid follows the electrode layout to keep contact sampling independent of the drawing origin. Averaging over the four cell diagonals preserves mirror symmetry in the field and secretion estimates. One solve computes delivered current, branch currents and tetrahedral spatial fields. Two published uptake scenarios drive time-dependent carbachol transport from the finite anode gel. Integrating the falling drug share over charge avoids underestimating release when the gel depletes within a time step. Inspect labels forearm anatomy and the eccrine sampling band by depth, shows tissue concentration over time, and estimates rate and cumulative secretion for a movable circular inlet using local concentration and independently sourced gland recruitment and reference flow. Absolute inlet maps and probe curves use the same collection start and duration, so a delayed collection excludes earlier secretion while retaining the drug history. The probe identifies the weakest continuous ten minutes in each scenario to compare sustained inlet supply. Shorter windows use their full duration. The electrical results include the 5 mm depth used in the Kim comparison.

## Impact

Designers can compare electrode geometry and electrical assumptions in Base MATLAB. The direct secretion scenarios combine independent literature values for local carbachol recruitment and uptake with mean forearm gland density and the central half of early human carbachol-stimulated gland flows. The local concentration uses an interstitial fluid volume, and glands are recruited at each modeled depth within a band centred on the dermal–fat boundary. Inspect distinguishes anatomical pores under the inlet from equivalent active glands at each scenario’s peak so designers can identify estimates that depend on very few glands. The uniform reaction uses exponential decay so increasing the time step does not slow the assumed clearance of existing drug. The transport model uses a free-water diffusion reference derived from measured carbachol mobility. Carbachol uptake includes an estimate of passive release while the gel remains in contact, including at zero current.

## Compatibility and limits

The bulk solver uses polygon overlap for partial electrical contacts and gel exchange. Refinement remains necessary for small openings and local fields near contact edges. The estimated secretion response requires independent validation. See the [App manual](../../use/apps/wearable/iontophoresis-design/README.md).
