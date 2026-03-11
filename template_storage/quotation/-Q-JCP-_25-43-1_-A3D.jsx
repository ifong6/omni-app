const Template = ({ props, setProps }) => {
  const formatCurrency = (amount) => {
    if (!amount || Number(amount) === 0) return '—';
    return '$' + Number(amount).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  };
  // Auto-calculate totals
  const subtotal = props.items?.reduce((sum, item) => sum + (item.quantity * item.unit_price), 0) || 0;
  const total = subtotal;

  const handleItemChange = (index, field, value) => {
    const newItems = [...(props.items || [])];
    newItems[index] = { ...newItems[index], [field]: value };
    setProps({ ...props, items: newItems });
  };

  const deleteItem = (index) => {
    const newItems = props.items?.filter((_, i) => i !== index) || [];
    setProps({ ...props, items: newItems });
  };

  const addItem = () => {
    const newItems = [...(props.items || [])];
    newItems.push({
      description: "",
      quantity: 0,
      unit: "",
      unit_price: 0
    });
    setProps({ ...props, items: newItems });
  };

  return (
    <div className="relative w-full font-sans text-sm">
      <header className="text-center mb-6">
        <h1 className="text-[28px] font-bold tracking-wider mb-1" style={{ fontWeight: 700, fontSize: '28px', textAlign: 'center' }}>浚珀工程顧問有限公司</h1>
        <p className="text-base font-bold tracking-wide" style={{ fontWeight: 700, fontSize: '16px', letterSpacing: '1px', textAlign: 'center' }}>CHUNPAK ENGINEERING CONSULTANCY, LTD.</p>
      </header>

      <section className="meta-info mb-8">
        <div className="flex justify-between">
          <div className="space-y-1">
            <div className="flex">
              <span className="w-12 shrink-0 font-medium">客戶：</span>
              <span className="font-medium">{props.customer_name}</span>
            </div>
            <div className="flex">
              <span className="w-12 shrink-0 font-medium">地址：</span>
              <span className="font-medium" style={{ whiteSpace: "pre-wrap" }}>{props.customer_address}</span>
            </div>
          </div>
          <div className="space-y-1">
            <div className="flex">
              <span className="w-12 shrink-0 font-medium">編號：</span>
              <span className="font-medium">{props.quotation_number}</span>
            </div>
            <div className="flex">
              <span className="w-12 shrink-0 font-medium">日期：</span>
              <span className="font-medium">{props.date}</span>
            </div>
          </div>
        </div>
      </section>

      <div className="text-center mb-6">
        <h2 className="text-2xl font-bold" style={{ fontWeight: 700, fontSize: '24px', textAlign: 'center' }}>報價單 Quotation</h2>
      </div>

      <div className="mb-3">
        <span className="font-medium" style={{ fontWeight: 400 }}>項目名稱：</span>
        <span className="font-medium">{props.project_name}</span>
      </div>

      <section className="quotation-table mb-6">
        <table className="w-full border-collapse border border-black">
          <thead>
            <tr>
              <th className="w-[8%] border border-black py-2 px-1 font-bold text-center" style={{ fontWeight: 700, textAlign: 'center' }}>序號</th>
              <th className="w-[45%] border border-black py-2 px-1 font-bold text-center" style={{ fontWeight: 700, textAlign: 'center' }}>內容</th>
              <th className="w-[8%] border border-black py-2 px-1 font-bold text-center" style={{ fontWeight: 700, textAlign: 'center' }}>數量</th>
              <th className="w-[8%] border border-black py-2 px-1 font-bold text-center" style={{ fontWeight: 700, textAlign: 'center' }}>單位</th>
              <th className="w-[15%] border border-black py-2 px-1 font-bold text-center" style={{ fontWeight: 700, textAlign: 'center' }}>單價（澳門元）</th>
              <th className="w-[16%] border border-black py-2 px-1 font-bold text-center" style={{ fontWeight: 700, textAlign: 'center' }}>小計（澳門元）</th>
              {props.interactive && <th className="w-[5%] border border-black py-2 px-1"></th>}
            </tr>
          </thead>
          <tbody>
            {(props.items || []).map((item, index) => (
              <tr key={index}>
                <td className="border border-black py-3 px-1 text-center font-medium">{index + 1}</td>
                <td className="border border-black py-3 px-1 font-medium">
                  {props.interactive ? (
                    <textarea
                      value={item.description || ""}
                      onChange={(e) => handleItemChange(index, 'description', e.target.value)}
                      className="bg-transparent outline-none w-full resize-none"
                      rows="1"
                    />
                  ) : (
                    <span style={{ whiteSpace: "pre-wrap" }}>{item.description}</span>
                  )}
                </td>
                <td className="border border-black py-3 px-1 text-center font-medium">
                  {props.interactive ? (
                    <input
                      type="number"
                      value={item.quantity || 0}
                      onChange={(e) => handleItemChange(index, 'quantity', parseFloat(e.target.value) || 0)}
                      className="bg-transparent outline-none w-full text-center"
                    />
                  ) : (
                    <span>{item.quantity}</span>
                  )}
                </td>
                <td className="border border-black py-3 px-1 text-center font-medium">
                  {props.interactive ? (
                    <input
                      type="text"
                      value={item.unit || ""}
                      onChange={(e) => handleItemChange(index, 'unit', e.target.value)}
                      className="bg-transparent outline-none w-full text-center"
                    />
                  ) : (
                    <span>{item.unit}</span>
                  )}
                </td>
                <td className="border border-black py-3 px-1 text-right pr-3 font-medium">
                  {props.interactive ? (
                    <input
                      type="number"
                      step="0.01"
                      value={item.unit_price || 0}
                      onChange={(e) => handleItemChange(index, 'unit_price', parseFloat(e.target.value) || 0)}
                      className="bg-transparent outline-none w-full text-right"
                    />
                  ) : (
                    <span>{formatCurrency(item.unit_price)}</span>
                  )}
                </td>
                <td className="border border-black py-3 px-1 text-right pr-3 font-medium">
                  {formatCurrency(((item.quantity || 0) * (item.unit_price || 0)))}
                </td>
                {props.interactive && (
                  <td className="border border-black py-3 px-1 text-center">
                    <button
                      onClick={() => deleteItem(index)}
                      className="text-red-500 hover:text-red-700 font-bold"
                    >
                      ×
                    </button>
                  </td>
                )}
              </tr>
            ))}
            <tr>
              <td colSpan={props.interactive ? 6 : 5} className="border border-black py-3 px-1 text-right font-bold pr-3" style={{ fontWeight: 700, textAlign: 'right' }}>
                總金額（澳門元）：
              </td>
              <td className="border border-black py-3 px-1 text-right font-bold pr-3">{formatCurrency(total)}</td>
              {props.interactive && <td className="border border-black py-3 px-1"></td>}
            </tr>
          </tbody>
        </table>
        {props.interactive && (
          <button
            onClick={addItem}
            className="mt-2 px-4 py-2 bg-blue-500 text-white rounded hover:bg-blue-600"
          >
            Add Item
          </button>
        )}
      </section>

      <section className="remarks mb-16">
        <p className="font-bold mb-2" style={{ fontWeight: 700 }}>備註：</p>
        {props.interactive ? (
          <textarea
            value={props.remarks || ""}
            onChange={(e) => setProps({ ...props, remarks: e.target.value })}
            className="w-full min-h-[120px] border border-gray-300 p-2 resize-y"
            style={{ whiteSpace: "pre-wrap" }}
          />
        ) : (
          <div style={{ whiteSpace: "pre-wrap" }} className="font-medium">
            {props.remarks}
          </div>
        )}
      </section>

      <footer>
        <div className="flex justify-between px-4">
          <div className="w-56">
            <p className="mb-16 font-medium" style={{ textAlign: 'left' }}>客戶簽署</p>
            <div className="border-b border-black mb-2 w-60"></div>
            <p className="mb-1 font-medium">姓名：</p>
            <p className="font-medium">日期：</p>
          </div>
          <div className="w-56">
            <div className="border-b border-black mb-2 mt-16 w-60"></div>
            <p className="mb-1 font-medium">姓名：{props.prepared_by}</p>
            <p className="font-medium">日期：{props.prepared_date}</p>
          </div>
        </div>

        <div className="mt-24 text-xs flex justify-between items-start">
          <div className="flex-1 font-medium" style={{ fontSize: '12px' }}>地址：澳門宋玉生廣場180號東南亞商業中心4樓A</div>
          <div className="flex-1 text-center font-medium" style={{ fontSize: '12px' }}>電話：(853)28530688</div>
          <div className="flex-1 text-right font-medium" style={{ fontSize: '12px' }}>email:chunpak.consultancy@gmail.com</div>
        </div>
      </footer>
    </div>
  );
};