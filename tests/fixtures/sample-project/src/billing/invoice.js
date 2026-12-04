function total(lines) {
  return lines.reduce((sum, line) => sum + line.priceCents * line.qty, 0);
}

module.exports = { total };
