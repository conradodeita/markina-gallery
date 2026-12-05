type WatermarkPreviewCalculation = {
  width: number;
  height: number;
  textWidthAt100: number;
  textHeightAt100: number;
  direction: string;
  coverage: number;
  shadow: boolean;
};

export function calculateWatermarkPreviewFontSize({
  width,
  height,
  textWidthAt100,
  textHeightAt100,
  direction,
  coverage,
  shadow,
}: WatermarkPreviewCalculation) {
  const margin = Math.max(4, Math.round(Math.min(width, height) * 0.025));
  const innerWidth = Math.max(1, width - (margin * 2));
  const innerHeight = Math.max(1, height - (margin * 2));
  const axis = direction === "horizontal"
    ? innerWidth
    : direction === "vertical"
      ? innerHeight
      : Math.hypot(innerWidth, innerHeight);
  const naturalScale = (axis * Math.max(10, Math.min(96, coverage)) / 100) / Math.max(1, textWidthAt100);
  const naturalFontSize = Math.max(1, 100 * naturalScale);
  const shadowOffset = shadow ? Math.max(2, naturalFontSize * 0.025) : 0;
  const gutter = Math.max(5, shadowOffset + 3);
  const layerWidth = (textWidthAt100 * naturalScale) + (gutter * 2) + shadowOffset;
  const layerHeight = (textHeightAt100 * naturalScale) + (gutter * 2) + shadowOffset;
  const angle = direction === "vertical" ? 90 : direction === "diagonal" ? 35 : 0;
  const angleRadians = angle * Math.PI / 180;
  const rotatedWidth = (layerWidth * Math.abs(Math.cos(angleRadians))) + (layerHeight * Math.abs(Math.sin(angleRadians)));
  const rotatedHeight = (layerWidth * Math.abs(Math.sin(angleRadians))) + (layerHeight * Math.abs(Math.cos(angleRadians)));
  const containment = Math.min(1, innerWidth / Math.max(1, rotatedWidth), innerHeight / Math.max(1, rotatedHeight));
  return Math.max(1, naturalFontSize * containment);
}
