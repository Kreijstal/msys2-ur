// Owned loopback TDS fixture for the bundled System.Data.SqlClient.
#pragma warning disable CS0618 // Exercise the exact SqlClient dependency shipped with PowerShell 7.4.
using System;
using System.Buffers.Binary;
using System.Data;
using System.Data.SqlClient;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading.Tasks;

public static class SqlResults
{
    static void Require(bool value,string message){if(!value)throw new Exception(message);}
    static async Task<(byte Type,byte Status,byte[] Payload)> Read(Stream stream)
    {
        byte[] header=new byte[8];await stream.ReadExactlyAsync(header);
        int length=BinaryPrimitives.ReadUInt16BigEndian(header.AsSpan(2));
        Require(length>=8 && (header[1]&1)!=0,"single complete TDS packet");
        byte[] payload=new byte[length-8];await stream.ReadExactlyAsync(payload);return(header[0],header[1],payload);
    }
    static async Task Write(Stream stream,byte[] payload,byte number=1,bool last=true)
    {
        byte[] header={4,(byte)(last ? 1 : 0),0,0,0,0,number,0};
        BinaryPrimitives.WriteUInt16BigEndian(header.AsSpan(2),checked((ushort)(payload.Length+8)));
        await stream.WriteAsync(header);await stream.WriteAsync(payload);await stream.FlushAsync();
    }
    static void Done(BinaryWriter writer,bool rows=false)
    {writer.Write((byte)0xfd);writer.Write((ushort)(rows?0x10:0));writer.Write((ushort)0);writer.Write((long)(rows?1:0));}
    static byte[] Login()
    {
        using var bytes=new MemoryStream();using var writer=new BinaryWriter(bytes,Encoding.Unicode,true);
        const string name="SourceFixture";
        writer.Write((byte)0xad);writer.Write((ushort)(10+2*name.Length));
        writer.Write((byte)1);writer.Write(new byte[]{0x74,0,0,4});writer.Write((byte)name.Length);writer.Write(Encoding.Unicode.GetBytes(name));
        writer.Write(new byte[]{15,0,7,208});Done(writer);return bytes.ToArray();
    }
    const string Query = "SELECT N'Grüße 世界 😀' AS Label UNION ALL SELECT NULL; SELECT 42 AS Answer";
    const string Label = "Grüße 世界 😀";

    static void Column(BinaryWriter writer, string name, bool text)
    {
        writer.Write((byte)0x81);
        writer.Write((ushort)1);
        writer.Write(0u);
        writer.Write((ushort)(text ? 1 : 0));
        if (text)
        {
            writer.Write((byte)0xe7); // NVARCHAR
            writer.Write((ushort)100);
            writer.Write(new byte[]{9,4,0xd0,0,52});
        }
        else writer.Write((byte)0x38); // INT
        writer.Write((byte)name.Length);
        writer.Write(Encoding.Unicode.GetBytes(name));
    }

    static async Task Results(Stream stream, bool reset)
    {
        using var buffer = new MemoryStream();
        using var writer = new BinaryWriter(buffer, Encoding.Unicode, true);
        // ENVCHANGE with empty new and old fields acknowledges a pooled reset.
        if (reset) writer.Write(new byte[] { 0xe3, 3, 0, 18, 0, 0 });
        Column(writer, "Label", true);
        writer.Write((byte)0xd1);
        byte[] text = Encoding.Unicode.GetBytes(Label);
        writer.Write((ushort)text.Length);
        writer.Write(text);
        int split = (int)buffer.Length - 2; // Split the emoji's UTF-16 surrogate pair.
        writer.Write((byte)0xd1);
        writer.Write(ushort.MaxValue);
        writer.Write((byte)0xfd);
        writer.Write((ushort)0x11); // DONE_MORE | DONE_COUNT
        writer.Write((ushort)0);
        writer.Write(2L);
        Column(writer, "Answer", false);
        writer.Write((byte)0xd1);
        writer.Write(42);
        Done(writer, true);
        byte[] data = buffer.ToArray();
        await Write(stream, data[..split], 1, false);
        await Write(stream, data[split..], 2);
    }

    static async Task Peer(TcpListener listener, bool pooled)
    {
        using var socket = await listener.AcceptTcpClientAsync();
        using var stream = socket.GetStream();
        Require((await Read(stream)).Type == 0x12, "prelogin");
        await Write(stream, new byte[]{0,0,16,0,6,1,0,22,0,1,4,0,23,0,1,0xff,15,0,7,208,0,0,2,0});
        Require((await Read(stream)).Type == 0x10, "login");
        await Write(stream, Login());
        for (int i = 0; i < (pooled ? 4 : 2); i++)
        {
            var batch = await Read(stream);
            Require(batch.Type == 1, "batch");
            int offset = BinaryPrimitives.ReadInt32LittleEndian(batch.Payload);
            Require(Encoding.Unicode.GetString(batch.Payload, offset, batch.Payload.Length-offset) == Query, "Unicode batch");
            bool reset = i == 2;
            Require((batch.Status & 0x18) == (reset ? 0x08 : 0), "reset only on first batch after checkout");
            await Results(stream, reset);
        }
    }

    public static async Task Run()
    {
        await Exercise(false);
        await Exercise(true);
    }

    static async Task Exercise(bool pooled)
    {
        using var listener = new TcpListener(IPAddress.Loopback, 0);
        listener.Start();
        var peer = Peer(listener, pooled);
        int port = ((IPEndPoint)listener.LocalEndpoint).Port;
        string settings = $"Server=tcp:127.0.0.1,{port};User ID=fixture;Password=fixture;Encrypt=false;Pooling={pooled};Max Pool Size=1;Connect Timeout=5";
        using var first = new SqlConnection(settings);
        try
        {
            await first.OpenAsync();
            Guid id = first.ClientConnectionId;
            await CheckResults(first);
            first.Close();
            if (pooled)
            {
                using var second = new SqlConnection(settings);
                second.Open();
                Require(id != Guid.Empty && second.ClientConnectionId == id, "reuse physical connection");
                await CheckResults(second);
            }
            await peer.WaitAsync(TimeSpan.FromSeconds(5));
        }
        finally
        {
            if (pooled) SqlConnection.ClearPool(first);
        }
    }

    static async Task CheckResults(SqlConnection connection)
    {
        using var adapter = new SqlDataAdapter(Query, connection);
        using var data = new DataSet();
        Require(adapter.Fill(data) == 2 && data.Tables.Count == 2, "table count");
        var first = data.Tables[0];
        Require(first.Columns["Label"].DataType == typeof(string) && first.Rows.Count == 2, "schema");
        Require((string)first.Rows[0]["Label"] == Label && first.Rows[1].IsNull("Label"), "adapter Unicode/NULL");
        Require((int)data.Tables[1].Rows[0]["Answer"] == 42, "adapter second result");
        using var command = new SqlCommand(Query, connection);
        using var reader = await command.ExecuteReaderAsync(CommandBehavior.SequentialAccess);
        Require(await reader.ReadAsync() && await reader.GetFieldValueAsync<string>(0) == Label, "reader Unicode");
        Require(await reader.ReadAsync() && await reader.IsDBNullAsync(0) && !await reader.ReadAsync(), "reader NULL");
        Require(await reader.NextResultAsync() && reader.GetName(0) == "Answer", "reader second schema");
        Require(await reader.ReadAsync() && reader.GetInt32(0) == 42, "reader second value");
        Require(!await reader.ReadAsync() && !await reader.NextResultAsync(), "end of results");
    }
}
