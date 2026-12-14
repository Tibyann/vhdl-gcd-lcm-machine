-- gcdlcm_main.vhd
-- Top-level GCD-LCM Machine

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity gcdlcm_main is
    port(
        CLOCK    : in std_logic;
        RESET    : in std_logic := '1';
        BAUD_SEL : in std_logic_vector(1 downto 0) := "00";
		  SEL_OUT  : out std_logic_vector(1 downto 0);
		  CLK_OUT  : out std_logic;
        TX       : out std_logic := '1';
        RX       : in std_logic;
        IDLE     : out std_logic;
        TX_BUSY  : out std_logic;
        RX_BUSY  : out std_logic;
        TOP_BUSY : out std_logic
    );
end gcdlcm_main;

architecture rtl of gcdlcm_main is
    type state_type is (IDLE_STATE, RECEIVE_STATE, BUSY_STATE, TRANSMIT_STATE);
    signal state          : state_type := IDLE_STATE;

    signal tx_data        : std_logic_vector(7 downto 0) := (others => '0');
    signal tx_start       : std_logic := '0';
    signal tx_busy_i      : std_logic := '0';
    signal tx_start_pending : std_logic := '0';
    signal rx_data        : std_logic_vector(7 downto 0);
    signal rx_valid       : std_logic;
    signal rx_error       : std_logic;
    signal rx_reset       : std_logic;
    signal rx_start_meta  : std_logic := '1';
    signal rx_start_sync  : std_logic := '1';

    signal a              : std_logic_vector(15 downto 0) := (others => '0');
    signal b              : std_logic_vector(15 downto 0) := (others => '0');
    signal c              : std_logic_vector(15 downto 0) := (others => '0');
    signal gcd_result     : std_logic_vector(15 downto 0);
    signal lcm_result     : std_logic_vector(47 downto 0);
    signal start_top      : std_logic := '0';
    signal busy_top       : std_logic;

    signal rx_count       : integer range 0 to 6 := 0;
    signal tx_count       : integer range 0 to 7 := 0;
    signal top_was_busy   : std_logic := '0';
    signal tx_was_busy    : std_logic := '0';
begin
    IDLE     <= '1' when state = IDLE_STATE else '0';
    RX_BUSY  <= '1' when state = RECEIVE_STATE else '0';
    TOP_BUSY <= busy_top;
    rx_reset <= '1' when state = IDLE_STATE else '0';
    TX_BUSY  <= tx_busy_i;
	 SEL_OUT <= BAUD_SEL;
	 CLK_OUT <= CLOCK;

    uart_tx : entity work.gcdlcm_uart_tx
        port map(
            i_CLOCK    => CLOCK,
            i_BAUD_SEL => BAUD_SEL,
            i_START    => tx_start,
            o_BUSY     => tx_busy_i,
            i_DATA     => tx_data,
            o_TX_LINE  => TX
        );

    uart_rx : entity work.gcdlcm_uart_rx
        port map(
            i_CLOCK         => CLOCK,
            i_BAUD_SEL      => BAUD_SEL,
            i_RX            => RX,
            i_RST           => rx_reset,
            o_DATA          => rx_data,
            o_VALID         => rx_valid,
            o_sig_CRRP_DATA => rx_error,
            o_BUSY          => open
        );

    machine : entity work.top_gcd_lcm
        port map(
            A        => a,
            B        => b,
            C        => c,
            clk      => CLOCK,
            start    => start_top,
            GCD      => gcd_result,
            LCM      => lcm_result,
            cycle_count => open,
            busy     => busy_top,
            done     => open
        );

    process(CLOCK)
    begin
        if rising_edge(CLOCK) then
            rx_start_meta <= RX;
            rx_start_sync <= rx_start_meta;
            tx_start <= '0';

            if RESET = '0' then
                state <= IDLE_STATE;
                tx_data <= (others => '0');
                tx_start <= '0';
                tx_start_pending <= '0';
                a <= (others => '0');
                b <= (others => '0');
                c <= (others => '0');
                start_top <= '0';
                rx_count <= 0;
                tx_count <= 0;
                top_was_busy <= '0';
                tx_was_busy <= '0';
            else
                case state is
                    when IDLE_STATE =>
                        start_top <= '0';
                        rx_count <= 0;
                        tx_count <= 0;
                        top_was_busy <= '0';
                        tx_was_busy <= '0';
                        tx_start_pending <= '0';

                        if rx_start_sync = '0' then
                            state <= RECEIVE_STATE;
                        end if;

                    when RECEIVE_STATE =>
                        if rx_error = '1' then
                            state <= IDLE_STATE;
                            rx_count <= 0;
                            a <= (others => '0');
                            b <= (others => '0');
                            c <= (others => '0');
                            start_top <= '0';
                        elsif rx_valid = '1' then
                            case rx_count is
                                when 0 => a(15 downto 8) <= rx_data;
                                when 1 => a(7 downto 0)  <= rx_data;
                                when 2 => b(15 downto 8) <= rx_data;
                                when 3 => b(7 downto 0)  <= rx_data;
                                when 4 => c(15 downto 8) <= rx_data;
                                when 5 =>
                                    c(7 downto 0) <= rx_data;
                                    rx_count <= 6;
                                    start_top <= '1';
                                    state <= BUSY_STATE;
                                when others => null;
                            end case;

                            if rx_count < 5 then
                                rx_count <= rx_count + 1;
                            end if;
                        end if;

                    when BUSY_STATE =>
                        if busy_top = '1' then
                            start_top <= '0';
                            top_was_busy <= '1';
                        elsif top_was_busy = '1' then
                            tx_count <= 0;
                            tx_was_busy <= '0';
                            state <= TRANSMIT_STATE;
                        end if;

                    when TRANSMIT_STATE =>
                        start_top <= '0';
                        if tx_start_pending = '1' then
                            tx_start_pending <= '0';
                        elsif tx_was_busy = '0' then
                            if tx_busy_i = '1' then
                                tx_was_busy <= '1';
                            else
                                case tx_count is
                                    when 0 => tx_data <= gcd_result(15 downto 8);
                                    when 1 => tx_data <= gcd_result(7 downto 0);
                                    when 2 => tx_data <= lcm_result(47 downto 40);
                                    when 3 => tx_data <= lcm_result(39 downto 32);
                                    when 4 => tx_data <= lcm_result(31 downto 24);
                                    when 5 => tx_data <= lcm_result(23 downto 16);
                                    when 6 => tx_data <= lcm_result(15 downto 8);
                                    when others => tx_data <= lcm_result(7 downto 0);
                                end case;
                                tx_start <= '1';
                                tx_start_pending <= '1';
                            end if;
                        elsif tx_busy_i = '0' then
                            tx_was_busy <= '0';
                            if tx_count = 7 then
                                a <= (others => '0');
                                b <= (others => '0');
                                c <= (others => '0');
                                rx_count <= 0;
                                tx_count <= 0;
                                top_was_busy <= '0';
                                tx_start_pending <= '0';
                                state <= IDLE_STATE;
                            else
                                tx_count <= tx_count + 1;
                            end if;
                        end if;
                end case;
            end if;
        end if;
    end process;
end rtl;
