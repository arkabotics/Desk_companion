# Perception rules

- M03 retains source, capture time, frame sequence and calibration identifiers
  across replay. Expose missing, delayed, reordered and dropped frames.
- M04 records the model, preprocessing, class map, thresholds and uncertainty
  with predictions. Keep ground truth out of the inference path.
- M05 associates tracks within a stream and session. Test occlusion, similar
  objects, ID switches and stream resets. Leave durable identity decisions to M07.
- M06 declares origin, axes, units, transform direction, calibration validity and
  uncertainty. Never infer metric position from pixels without adequate geometry.
  Reject unusable transforms and test known reference points.
- Audit labels and split by independent scenes or sessions before sampling
  frames. Evaluate on unseen layouts. Report detection errors by class, tracking
  continuity, spatial error and capture-to-observation latency as applicable.
