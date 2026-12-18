import SwiftUI

extension View {
    /// The same material the system tab bar uses, so chat bars match it exactly:
    /// Liquid Glass on iOS 26+, the standard bar material on earlier versions.
    @ViewBuilder
    func barGlass<S: Shape>(in shape: S) -> some View {
        if #available(iOS 26.0, *) {
            self.glassEffect(.regular.interactive(), in: shape)
        } else {
            self.background(.bar, in: shape)
        }
    }
}
