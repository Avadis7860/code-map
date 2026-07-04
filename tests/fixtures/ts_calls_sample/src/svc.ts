export class Engine {
  start(): number {
    return this.spin() // -> self (this.method)
  }
  spin(): number {
    return 1
  }
}

export class Widget {
  paint(): number {
    return 2
  }
}
